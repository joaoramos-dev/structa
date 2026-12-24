"""Execute a generated migration and check its result before keeping it."""

from __future__ import annotations

import csv
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext
from pathlib import Path

import psycopg

from structa_core.etl_sql import MigrationSql, generate
from structa_core.migration import MigrationSpec
from structa_core.schema import Schema, Table
from structa_core.transforms import TransformError, Value, apply_pipeline, normalize

# What a folder may hold (ADR 0009). An upload has to respect the same numbers.
MAX_TABLE_BYTES = 50_000_000
MAX_TEXT_BYTES = 5_000_000  # schemas, specifications and reviews
MAX_ROWS = 1_000_000

# Rows of one source table, in schema column order. None is NULL.
SourceRows = Sequence[Sequence[Value]]


class MigrationError(Exception):
    """The migration cannot run, or its result cannot be trusted. Nothing was kept."""


@dataclass(frozen=True)
class Reject:
    source_table: str
    source_row: int
    source_key: str | None
    target_table: str
    target_column: str
    code: str


@dataclass(frozen=True)
class Reconciliation:
    """Every source row or amount is either loaded or rejected."""

    target_table: str
    metric: str
    target_column: str | None
    source: Decimal
    loaded: Decimal
    rejected: Decimal


@dataclass(frozen=True)
class Outcome:
    committed: bool
    rejects: tuple[Reject, ...]
    reconciliation: tuple[Reconciliation, ...]


def shorten(names: Sequence[str]) -> str:
    text = str(names)
    return text if len(text) <= 300 else f"{text[:300]}... ({len(names)} columns)"


def read_text(path: Path, limit: int) -> str:
    """Read a UTF-8 file, or refuse it before it fills the memory."""
    with path.open("rb") as file:
        content = file.read(limit + 1)
    if len(content) > limit:
        raise MigrationError(f"{path.name}: larger than the {limit:,} bytes accepted")
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MigrationError(f"{path.name}: not a valid UTF-8 file ({exc})") from exc


def read_schema(path: Path) -> Schema:
    return Schema.model_validate_json(read_text(path, MAX_TEXT_BYTES))


def read_table(path: Path, table: Table) -> list[tuple[Value, ...]]:
    """Read a CSV file strictly. Empty cells are NULL, quoted or not."""
    expected = [c.name for c in table.columns]
    if not path.exists():
        raise MigrationError(f"{path.name}: file not found")
    if path.stat().st_size > MAX_TABLE_BYTES:
        raise MigrationError(f"{path.name}: larger than the {MAX_TABLE_BYTES:,} bytes accepted")
    rows: list[tuple[Value, ...]] = []
    try:
        with path.open(encoding="utf-8", newline="") as file:
            reader = csv.reader(file, strict=True)
            header = next(reader, [])
            if header != expected:
                raise MigrationError(
                    f"{path.name}: header is {shorten(header)}, expected {shorten(expected)}"
                )
            for cells in reader:
                if len(rows) == MAX_ROWS:
                    raise MigrationError(f"{path.name}: more than the {MAX_ROWS:,} rows accepted")
                if len(cells) != len(expected):
                    raise MigrationError(
                        f"{path.name}, line {reader.line_num}: "
                        f"{len(cells)} cells, expected {len(expected)}"
                    )
                rows.append(tuple(cell or None for cell in cells))
    except (csv.Error, UnicodeDecodeError) as exc:
        raise MigrationError(f"{path.name}: not a valid UTF-8 CSV file ({exc})") from exc
    return rows


def _check_with_python(
    spec: MigrationSpec,
    source: Schema,
    target: Schema,
    rows: Mapping[str, SourceRows],
    outcome: Outcome,
) -> None:
    """Recompute the loaded amounts from the source with the Python transforms.

    The totals in the script compare the database with itself; this compares it
    with an independent implementation of the same specification.
    """
    rejected: dict[str, set[int]] = defaultdict(set)
    for item in outcome.rejects:
        rejected[item.target_table].add(item.source_row)
    rule_of = {rule.target: rule for rule in spec.tables}

    for line in outcome.reconciliation:
        rule = rule_of[line.target_table]
        kept = [
            row
            for number, row in enumerate(rows[rule.source], start=1)
            if number not in rejected[rule.target]
        ]
        expected = Decimal(len(kept))
        if line.metric == "sum":
            column = next(c for c in rule.columns if c.target == line.target_column)
            type_ = target.table(rule.target).column(column.target).type
            names = [c.name for c in source.table(rule.source).columns]
            positions = [names.index(s) for s in column.sources]
            try:
                values = [
                    normalize(apply_pipeline(column.transforms, [row[p] for p in positions]), type_)
                    for row in kept
                ]
            except TransformError as exc:
                raise MigrationError(f"{line.target_table}.{line.target_column}: {exc}") from exc
            with localcontext(prec=1000):
                expected = sum((Decimal(v) for v in values if v is not None), Decimal(0))
        if expected != line.loaded:
            raise MigrationError(
                f"{line.target_table} {line.metric} {line.target_column or ''}: "
                f"loaded {line.loaded}, expected {expected}"
            )


def _execute(cursor: psycopg.Cursor[tuple[object, ...]], script: str) -> None:
    # Bytes and no parameters: psycopg sends the script as it is.
    cursor.execute(script.encode())


def _load(
    cursor: psycopg.Cursor[tuple[object, ...]], sql: MigrationSql, rows: Mapping[str, SourceRows]
) -> None:
    _execute(cursor, sql.setup)
    for item in sql.staged:
        columns = ", ".join(f'"{c}"' for c in item.columns)
        with cursor.copy(f"COPY {item.staging} ({columns}) FROM STDIN".encode()) as copy:
            for row in rows[item.source]:
                copy.write_row(row)
    _execute(cursor, sql.load)


def migrate(
    connection: psycopg.Connection,
    spec: MigrationSpec,
    source: Schema,
    target: Schema,
    rows: Mapping[str, SourceRows],
    *,
    commit: bool,
) -> Outcome:
    """Run the migration in one transaction. Without ``commit``, undo it at the end."""
    try:
        sql = generate(spec, source, target)
    except ValueError as exc:
        raise MigrationError(str(exc)) from exc
    try:
        with (
            connection.transaction(force_rollback=not commit),
            connection.cursor() as cursor,
        ):
            _load(cursor, sql, rows)
            rejects = cursor.execute(
                "SELECT * FROM structa_rejects ORDER BY target_table, source_row, target_column"
            ).fetchall()
            totals = cursor.execute("SELECT * FROM structa_reconciliation").fetchall()
            outcome = Outcome(
                committed=commit,
                rejects=tuple(Reject(*row) for row in rejects),
                reconciliation=tuple(Reconciliation(*row) for row in totals),
            )
            _check_with_python(spec, source, target, rows, outcome)
    except psycopg.Error as exc:
        message = exc.diag.message_primary or str(exc)
        raise MigrationError(f"database: {message}") from exc
    return outcome
