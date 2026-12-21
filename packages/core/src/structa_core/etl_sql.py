"""Generate the PostgreSQL (16 or later) script that executes a migration specification.

The script is plain SQL text with no parameters, so the file a person downloads
is the one Structa runs. Two rules keep it safe:

- every name is a validated identifier and is always quoted, and every other
  text from the specification goes through ``_literal``;
- cell values never become SQL: they enter by COPY and stay data.

Each source table is staged as text. Each column pipeline becomes a chain of
LATERAL subqueries, one per step, that carry a value ``v`` and an error code
``e``; ``OFFSET 0`` keeps the planner from merging them, and CASE keeps a cast
from running on a value that failed its check. See ADR 0005.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from structa_core.migration import ROW_COLUMN, ColumnRule, TableRule, load_order, validate_spec
from structa_core.migration import MigrationSpec as Spec
from structa_core.schema import ColumnType, Schema, Table
from structa_core.transforms import (
    DATE_PATTERN,
    FALSE_WORDS,
    INTEGER_MAX,
    INTEGER_MIN,
    NUMBER_PATTERN,
    TIMESTAMP_PATTERN,
    TRUE_WORDS,
    Cast,
    Concat,
    Default,
    Identity,
    MapValues,
    ParseDate,
    Scale,
    Split,
    Transform,
    date_pattern,
)

# Schema that keeps the history of rejected rows and reconciliations.
HISTORY_SCHEMA = "structa"


class RejectCode(StrEnum):
    NOT_A_NUMBER = "not_a_number"
    NOT_AN_INTEGER = "not_an_integer"
    OUT_OF_RANGE = "out_of_range"
    NOT_A_BOOLEAN = "not_a_boolean"
    NOT_A_DATE = "not_a_date"
    NOT_A_TIMESTAMP = "not_a_timestamp"
    DATE_FORMAT = "date_format"
    UNMAPPED_CODE = "unmapped_code"
    REQUIRED_MISSING = "required_missing"
    PARENT_MISSING = "parent_missing"
    PARENT_REJECTED = "parent_rejected"
    DUPLICATE_KEY = "duplicate_key"


@dataclass(frozen=True)
class StagedTable:
    """A source table and the temporary table that receives its rows as text."""

    source: str
    staging: str
    columns: tuple[str, ...]


@dataclass(frozen=True)
class MigrationSql:
    """The parts of a migration, to run in this order inside one transaction."""

    setup: str
    staged: tuple[StagedTable, ...]
    load: str


_PHYSICAL = {
    ColumnType.TEXT: "text",
    ColumnType.INTEGER: "bigint",
    ColumnType.DECIMAL: "numeric",
    ColumnType.BOOLEAN: "boolean",
    ColumnType.DATE: "date",
    ColumnType.TIMESTAMP: "timestamp",
}
_NUMERIC = {ColumnType.INTEGER, ColumnType.DECIMAL}

# Same characters as transforms.WHITESPACE.
_WS = r"E' \t\n\r\f\x0B'"


def _name(*parts: str) -> str:
    return ".".join('"' + p.replace('"', '""') + '"' for p in parts)


def _literal(text: str) -> str:
    if "\x00" in text:
        raise ValueError("NUL characters cannot be stored in PostgreSQL")
    return "'" + text.replace("'", "''") + "'"


def _literals(texts: Sequence[str]) -> str:
    return ", ".join(_literal(t) for t in texts)


@dataclass(frozen=True)
class _StepSql:
    """SQL of one step over ``p.v``: checks in order, then the value."""

    checks: tuple[tuple[str, RejectCode], ...]
    value: str


_TRIMMED = f"btrim(p.v, {_WS})"
_NUMBER = f"{_TRIMMED}::numeric"
_NUMBER_CHECK = (f"{_TRIMMED} !~ {_literal(NUMBER_PATTERN)}", RejectCode.NOT_A_NUMBER)


def _normalize(type_: ColumnType) -> _StepSql | None:
    """SQL counterpart of ``transforms.normalize``."""
    match type_:
        case ColumnType.TEXT:
            return None
        case ColumnType.INTEGER:
            return _StepSql(
                checks=(
                    _NUMBER_CHECK,
                    (f"{_NUMBER} <> trunc({_NUMBER})", RejectCode.NOT_AN_INTEGER),
                    (
                        f"{_NUMBER} NOT BETWEEN {INTEGER_MIN} AND {INTEGER_MAX}",
                        RejectCode.OUT_OF_RANGE,
                    ),
                ),
                value=f"trunc({_NUMBER})::text",
            )
        case ColumnType.DECIMAL:
            return _StepSql(checks=(_NUMBER_CHECK,), value=f"trim_scale({_NUMBER})::text")
        case ColumnType.BOOLEAN:
            words = _literals(TRUE_WORDS + FALSE_WORDS)
            return _StepSql(
                checks=((f"lower({_TRIMMED}) NOT IN ({words})", RejectCode.NOT_A_BOOLEAN),),
                value=f"(lower({_TRIMMED}) IN ({_literals(TRUE_WORDS)}))::text",
            )
        case ColumnType.DATE:
            return _StepSql(
                checks=(
                    (f"{_TRIMMED} !~ {_literal(DATE_PATTERN)}", RejectCode.NOT_A_DATE),
                    (f"NOT pg_input_is_valid({_TRIMMED}, 'date')", RejectCode.NOT_A_DATE),
                ),
                value=_TRIMMED,
            )
        case ColumnType.TIMESTAMP:
            seconds = f"date_trunc('second', {_TRIMMED}::timestamp)"
            return _StepSql(
                checks=(
                    (f"{_TRIMMED} !~ {_literal(TIMESTAMP_PATTERN)}", RejectCode.NOT_A_TIMESTAMP),
                    (f"NOT pg_input_is_valid({_TRIMMED}, 'timestamp')", RejectCode.NOT_A_TIMESTAMP),
                ),
                value=f"to_char({seconds}, 'YYYY-MM-DD\"T\"HH24:MI:SS')",
            )


def _parse_date(step: ParseDate) -> _StepSql:
    pattern, directives = date_pattern(step.format)
    found = f"regexp_match({_TRIMMED}, {_literal(pattern)})"

    def part(directive: str) -> str:
        if directive not in directives:
            return "'00'"
        width = 4 if directive == "Y" else 2
        return f"lpad(({found})[{directives.index(directive) + 1}], {width}, '0')"

    day = f"{part('Y')} || '-' || {part('m')} || '-' || {part('d')}"
    moment = f"{day} || 'T' || {part('H')} || ':' || {part('M')} || ':' || {part('S')}"
    return _StepSql(
        checks=(
            (f"{_TRIMMED} !~ {_literal(pattern)}", RejectCode.DATE_FORMAT),
            (f"({moment}) !~ {_literal(TIMESTAMP_PATTERN)}", RejectCode.DATE_FORMAT),
            (f"NOT pg_input_is_valid({moment}, 'timestamp')", RejectCode.DATE_FORMAT),
        ),
        value=day if step.output == "date" else moment,
    )


def _step(step: Transform) -> _StepSql | None:
    match step:
        case Identity():
            return None
        case Cast(to=to):
            return _normalize(to)
        case Scale(factor=factor, ndigits=ndigits):
            scaled = f"round({_NUMBER} * {_literal(f'{factor:f}')}::numeric, {ndigits})::text"
            return _StepSql(checks=(_NUMBER_CHECK,), value=scaled)
        case MapValues(mapping=mapping):
            cases = " ".join(
                f"WHEN {_literal(code)} THEN {_literal(value)}" for code, value in mapping.items()
            )
            return _StepSql(
                checks=((f"p.v NOT IN ({_literals(list(mapping))})", RejectCode.UNMAPPED_CODE),),
                value=f"CASE p.v {cases} END",
            )
        case ParseDate():
            return _parse_date(step)
        case Split(separator=separator, index=index):
            taken = f"(string_to_array(p.v, {_literal(separator)}))[{index + 1}]"
            return _StepSql(checks=(), value=f"NULLIF(btrim({taken}, {_WS}), '')")
        case Concat() | Default():
            raise ValueError(f"{step.kind} must be the first step")


def _first(rule: ColumnRule) -> tuple[str, tuple[Transform, ...]]:
    """SQL of the starting value, and the steps left to apply."""
    first = rule.transforms[0] if rule.transforms else None
    if isinstance(first, Default):
        value = "NULL" if first.value is None else _literal(first.value)
        return value, rule.transforms[1:]
    inputs = [f"s.{_name(c)}" for c in rule.sources]
    if isinstance(first, Concat):
        joined = f"concat_ws({_literal(first.separator)}, {', '.join(inputs)})"
        return f"CASE WHEN num_nonnulls({', '.join(inputs)}) > 0 THEN {joined} END", (
            rule.transforms[1:]
        )
    return inputs[0], rule.transforms


def _column_chain(rule: ColumnRule, type_: ColumnType, number: int) -> tuple[list[str], str]:
    """LATERAL subqueries of one column, and the alias that holds its result."""
    start, steps = _first(rule)
    alias = f"c{number}_0"
    chain = [
        f"  CROSS JOIN LATERAL (SELECT ({start})::text AS v, NULL::text AS e OFFSET 0) AS {alias}"
    ]
    for step in [*(_step(s) for s in steps), _normalize(type_)]:
        if step is None:
            continue
        previous, alias = alias, f"c{number}_{len(chain)}"
        failed = "".join(f" WHEN {check} THEN {_literal(code)}" for check, code in step.checks)
        skipped = "".join(f" WHEN {check} THEN NULL" for check, _ in step.checks)
        chain.append(
            "  CROSS JOIN LATERAL (SELECT\n"
            f"    CASE WHEN p.v IS NULL THEN NULL{skipped} ELSE {step.value} END AS v,\n"
            f"    CASE WHEN p.v IS NULL THEN p.e{failed} END AS e\n"
            f"    FROM (SELECT {previous}.v, {previous}.e) AS p OFFSET 0) AS {alias}"
        )
    return chain, alias


def _create_table(schema: str, table: Table, migrated: set[str]) -> str:
    lines = []
    for column in table.columns:
        required = not column.nullable or column.name in table.primary_key
        suffix = " NOT NULL" if required else ""
        lines.append(f"  {_name(column.name)} {_PHYSICAL[column.type]}{suffix}")
    if table.primary_key:
        lines.append(f"  PRIMARY KEY ({', '.join(_name(c) for c in table.primary_key)})")
    lines += [
        f"  FOREIGN KEY ({_name(fk.column)}) "
        f"REFERENCES {_name(schema, fk.ref_table)} ({_name(fk.ref_column)})"
        for fk in table.foreign_keys
        if fk.ref_table in migrated
    ]
    body = ",\n".join(lines)
    return f"CREATE TABLE IF NOT EXISTS {_name(schema, table.name)} (\n{body}\n);"


_REJECT_COLUMNS = (
    "source_table text NOT NULL, source_row bigint NOT NULL, source_key text, "
    "target_table text NOT NULL, target_column text NOT NULL, code text NOT NULL"
)
_RECONCILIATION_COLUMNS = (
    "target_table text NOT NULL, metric text NOT NULL, target_column text, "
    "source numeric NOT NULL, loaded numeric NOT NULL, rejected numeric NOT NULL"
)


def _setup(order: Sequence[TableRule], target: Schema, staged: Sequence[StagedTable]) -> str:
    schema = target.system
    migrated = {rule.target for rule in order}
    parts = [
        "SET LOCAL standard_conforming_strings = on;",
        "SET LOCAL client_min_messages = warning;",
        "SET LOCAL search_path = pg_catalog;",
        f"CREATE SCHEMA IF NOT EXISTS {_name(schema)};",
        f"CREATE SCHEMA IF NOT EXISTS {_name(HISTORY_SCHEMA)};",
        f"CREATE TABLE IF NOT EXISTS {_name(HISTORY_SCHEMA, 'rejects')} "
        f"(run_at timestamptz NOT NULL, target_system text NOT NULL, {_REJECT_COLUMNS});",
        f"CREATE TABLE IF NOT EXISTS {_name(HISTORY_SCHEMA, 'reconciliation')} "
        f"(run_at timestamptz NOT NULL, target_system text NOT NULL, {_RECONCILIATION_COLUMNS});",
        f"CREATE TEMP TABLE structa_rejects ({_REJECT_COLUMNS}) ON COMMIT DROP;",
        f"CREATE TEMP TABLE structa_reconciliation ({_RECONCILIATION_COLUMNS}) ON COMMIT DROP;",
    ]
    parts += [_create_table(schema, target.table(rule.target), migrated) for rule in order]

    parts.append("-- Refuse a target that already has rows: nothing is duplicated or erased.")
    for rule in order:
        table = _name(schema, rule.target)
        parts.append(f"LOCK TABLE {table} IN SHARE ROW EXCLUSIVE MODE;")
        parts.append(
            f"DO $structa$ BEGIN IF EXISTS (SELECT 1 FROM {table}) THEN\n"
            f"  RAISE EXCEPTION 'target table {schema}.{rule.target} already has rows';\n"
            "END IF; END $structa$;"
        )
    for item in staged:
        columns = ", ".join(f"{_name(c)} text" for c in item.columns)
        parts.append(
            f"CREATE TEMP TABLE {item.staging} "
            f"({_name(ROW_COLUMN)} bigint GENERATED ALWAYS AS IDENTITY, {columns}) ON COMMIT DROP;"
        )
    return "\n".join(parts) + "\n"


def _load_table(
    rule: TableRule,
    source: Schema,
    target: Schema,
    staging: str,
    work: dict[str, tuple[str, dict[str, int]]],
) -> str:
    table = target.table(rule.target)
    number_of = {c.target: i for i, c in enumerate(rule.columns, start=1)}
    work_table = f"structa_work_{len(work) + 1}"

    chains: list[str] = []
    selected: list[str] = []
    for number, column_rule in enumerate(rule.columns, start=1):
        column = table.column(column_rule.target)
        chain, alias = _column_chain(column_rule, column.type, number)
        chains += chain
        error = f"{alias}.e"
        if not column.nullable or column.name in table.primary_key:
            missing = _literal(RejectCode.REQUIRED_MISSING)
            error = f"CASE WHEN {alias}.v IS NULL THEN COALESCE({alias}.e, {missing}) END"
        selected.append(f"  {alias}.v AS v{number}, {error} AS e{number}")

    key_columns = [f"s.{_name(c)}" for c in source.table(rule.source).primary_key]
    key = f"concat_ws(',', {', '.join(key_columns)})" if key_columns else "NULL::text"
    head = f"{_literal(rule.source)}, w.r, w.k, {_literal(rule.target)}"
    errors = ", ".join(f"({_literal(c)}, w.e{n})" for c, n in number_of.items())

    parts = [
        f"-- {rule.source} -> {rule.target}",
        f"CREATE TEMP TABLE {work_table} ON COMMIT DROP AS SELECT\n"
        f"  s.{_name(ROW_COLUMN)} AS r, {key} AS k, true AS ok,\n"
        + ",\n".join(selected)
        + f"\n  FROM {staging} AS s\n"
        + "\n".join(chains)
        + ";",
        f"INSERT INTO structa_rejects SELECT {head}, x.c, x.e\n"
        f"  FROM {work_table} AS w CROSS JOIN LATERAL (VALUES {errors}) AS x (c, e)\n"
        "  WHERE x.e IS NOT NULL;",
    ]

    for fk in table.foreign_keys:
        if fk.column not in number_of:
            continue
        parent_table, parent_numbers = work[fk.ref_table]
        same = f"q.v{parent_numbers[fk.ref_column]} = w.v{number_of[fk.column]}"
        parts.append(
            f"INSERT INTO structa_rejects SELECT {head}, {_literal(fk.column)},\n"
            f"  CASE WHEN EXISTS (SELECT 1 FROM {parent_table} AS q WHERE {same})\n"
            f"    THEN {_literal(RejectCode.PARENT_REJECTED)}"
            f" ELSE {_literal(RejectCode.PARENT_MISSING)} END\n"
            f"  FROM {work_table} AS w WHERE w.v{number_of[fk.column]} IS NOT NULL\n"
            f"  AND NOT EXISTS (SELECT 1 FROM {parent_table} AS q WHERE q.ok AND {same});"
        )

    mark = (
        f"UPDATE {work_table} SET ok = false WHERE r IN (SELECT source_row FROM structa_rejects "
        f"WHERE target_table = {_literal(rule.target)});"
    )
    parts.append(mark)
    if table.primary_key:
        keys = ", ".join(f"v{number_of[c]}" for c in table.primary_key)
        parts.append(
            f"INSERT INTO structa_rejects SELECT {head}, "
            f"{_literal(','.join(table.primary_key))}, {_literal(RejectCode.DUPLICATE_KEY)}\n"
            f"  FROM (SELECT *, row_number() OVER (PARTITION BY {keys} ORDER BY r) AS copy\n"
            f"    FROM {work_table} WHERE ok) AS w WHERE w.copy > 1;"
        )
        parts.append(mark)

    loaded = _name(target.system, rule.target)
    names = ", ".join(_name(c) for c in number_of)
    values = ", ".join(f"v{n}::{_PHYSICAL[table.column(c).type]}" for c, n in number_of.items())
    parts.append(
        f"INSERT INTO {loaded} ({names})\n"
        f"  SELECT {values}\n  FROM {work_table} WHERE ok ORDER BY r;"
    )

    parts.append(
        f"INSERT INTO structa_reconciliation SELECT {_literal(rule.target)}, 'rows', NULL,\n"
        f"  (SELECT count(*) FROM {staging}), (SELECT count(*) FROM {loaded}),\n"
        f"  (SELECT count(*) FROM {work_table} WHERE NOT ok);"
    )
    not_amounts = {*table.primary_key, *(fk.column for fk in table.foreign_keys)}
    for name, number in number_of.items():
        if table.column(name).type not in _NUMERIC or name in not_amounts:
            continue
        total = f"COALESCE(sum(v{number}::numeric), 0) FROM {work_table}"
        parts.append(
            f"INSERT INTO structa_reconciliation SELECT {_literal(rule.target)}, 'sum', "
            f"{_literal(name)},\n"
            f"  (SELECT {total}), (SELECT COALESCE(sum({_name(name)}), 0) FROM {loaded}),\n"
            f"  (SELECT {total} WHERE NOT ok);"
        )
    work[rule.target] = (work_table, number_of)
    return "\n".join(parts)


def generate(spec: Spec, source: Schema, target: Schema) -> MigrationSql:
    problems = validate_spec(spec, source, target)
    if problems:
        raise ValueError("invalid migration specification: " + "; ".join(problems))

    order = load_order(spec, target)
    staging: dict[str, StagedTable] = {}
    for rule in order:
        if rule.source not in staging:
            columns = tuple(c.name for c in source.table(rule.source).columns)
            staging[rule.source] = StagedTable(
                source=rule.source, staging=f"structa_src_{len(staging) + 1}", columns=columns
            )

    work: dict[str, tuple[str, dict[str, int]]] = {}
    parts = [
        _load_table(rule, source, target, staging[rule.source].staging, work) for rule in order
    ]
    parts.append(
        "-- Every source row and amount is either loaded or rejected; otherwise nothing is kept.\n"
        "DO $structa$ BEGIN IF EXISTS (SELECT 1 FROM structa_reconciliation\n"
        "  WHERE source <> loaded + rejected) THEN\n"
        "  RAISE EXCEPTION 'reconciliation failed';\n"
        "END IF; END $structa$;"
    )
    parts += [
        f"INSERT INTO {_name(HISTORY_SCHEMA, name)} "
        f"SELECT now(), {_literal(target.system)}, * FROM structa_{name};"
        for name in ("rejects", "reconciliation")
    ]
    staged = tuple(staging.values())
    return MigrationSql(
        setup=_setup(order, target, staged), staged=staged, load="\n".join(parts) + "\n"
    )


def render_script(sql: MigrationSql, spec: Spec) -> str:
    """The migration as one psql script, to run from the folder with the CSV files."""
    copies = []
    for item in sql.staged:
        columns = ", ".join(_name(c) for c in item.columns)
        copies.append(
            f"\\copy {item.staging} ({columns}) FROM '{item.source}.csv' "
            f"WITH (FORMAT csv, HEADER match, ENCODING 'UTF8', FORCE_NULL ({columns}))"
        )
    return "\n".join(
        [
            f"-- Structa migration: {spec.source_system} -> {spec.target_system}",
            "-- Needs PostgreSQL 16 or later. Run it from the folder with the CSV files:",
            '--   psql "$DATABASE_URL" -f migration.sql',
            "-- Everything happens in one transaction. Change COMMIT to ROLLBACK to simulate.",
            "\\set ON_ERROR_STOP on",
            "BEGIN;",
            sql.setup,
            *copies,
            "",
            sql.load,
            "SELECT * FROM structa_reconciliation;",
            "SELECT target_table, target_column, code, count(*) FROM structa_rejects",
            "  GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;",
            "COMMIT;",
            "",
        ]
    )
