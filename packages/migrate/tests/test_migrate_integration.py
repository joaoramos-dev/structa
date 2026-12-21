"""The generated SQL on a real PostgreSQL. Run with `uv run pytest -m integration`.

Tests run inside a transaction that is always undone, except the ones about what
is kept, which use a schema of their own and drop it.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal
from functools import partial
from pathlib import Path

import psycopg
import pytest
import yaml

from structa_core.consistency import parse_csv
from structa_core.gold import load_gold
from structa_core.migration import ColumnRule, MigrationSpec, TableRule, spec_from_gold
from structa_core.schema import Column, ColumnType, Schema, Table
from structa_core.transforms import (
    Cast,
    Concat,
    Default,
    MapValues,
    ParseDate,
    Scale,
    Split,
    Transform,
    TransformError,
    Value,
    apply_pipeline,
    normalize,
)
from structa_migrate.runner import MigrationError, Outcome, Reject, migrate, read_table

pytestmark = pytest.mark.integration

DATASETS = Path(__file__).parents[3] / "datasets"
DEV = DATASETS / "dev" / "loja_a__plataforma_x"
Rows = dict[str, list[tuple[Value, ...]]]


@pytest.fixture(scope="module")
def database() -> Iterator[psycopg.Connection]:
    dsn = os.environ.get("DATABASE_URL")
    assert dsn, "DATABASE_URL must be set for integration tests"
    with psycopg.connect(dsn, connect_timeout=5, autocommit=True) as connection:
        yield connection


@pytest.fixture
def undone(database: psycopg.Connection) -> Iterator[psycopg.Connection]:
    with database.transaction(force_rollback=True):
        yield database


@dataclass
class Pair:
    spec: MigrationSpec
    source: Schema
    target: Schema
    rows: Rows

    def migrate(self, connection: psycopg.Connection, *, commit: bool = True) -> Outcome:
        return migrate(connection, self.spec, self.source, self.target, self.rows, commit=commit)

    def renamed(self, system: str) -> Pair:
        return Pair(
            self.spec.model_copy(update={"target_system": system}),
            self.source,
            self.target.model_copy(update={"system": system}),
            self.rows,
        )

    def plant(self, table: str, row: int, column: str, value: Value) -> None:
        """Replace one source cell. Rows count from 1."""
        cells = list(self.rows[table][row - 1])
        cells[[c.name for c in self.source.table(table).columns].index(column)] = value
        self.rows[table][row - 1] = tuple(cells)


def _load_pair(folder: Path) -> Pair:
    source, target = (
        Schema.model_validate_json((folder / f"{side}.schema.json").read_text(encoding="utf-8"))
        for side in ("source", "target")
    )
    spec = spec_from_gold(load_gold((folder / "gold.yaml").read_text(encoding="utf-8")))
    rows = {
        r.source: read_table(folder / "source" / f"{r.source}.csv", source.table(r.source))
        for r in spec.tables
    }
    return Pair(spec, source, target, rows)


def _loaded(connection: psycopg.Connection, system: str, table: Table) -> list[dict[str, Value]]:
    columns = ", ".join(f'"{c.name}"::text' for c in table.columns)
    keys = ", ".join(f't."{n}"' for n in table.primary_key)
    query = f'SELECT {columns} FROM "{system}"."{table.name}" AS t ORDER BY {keys}'
    return [
        {c.name: normalize(v, c.type) for c, v in zip(table.columns, row, strict=True)}
        for row in connection.execute(query.encode()).fetchall()
    ]


def _integer(column: str, row: dict[str, Value]) -> int:
    return int(row[column] or 0)


@pytest.mark.parametrize(
    "folder", sorted(p.parent for p in DATASETS.glob("*/*/gold.yaml")), ids=lambda p: p.name
)
def test_gold_mapping_reproduces_every_target_cell(
    undone: psycopg.Connection, folder: Path
) -> None:
    pair = _load_pair(folder)

    outcome = pair.migrate(undone)

    assert outcome.rejects == ()
    for table in pair.target.tables:
        text = (folder / "target" / f"{table.name}.csv").read_text(encoding="utf-8")
        expected = [
            {c.name: normalize(row[c.name], c.type) for c in table.columns}
            for row in parse_csv(text)
        ]
        (key,) = table.primary_key
        expected = sorted(expected, key=partial(_integer, key))
        assert expected
        assert _loaded(undone, pair.target.system, table) == expected


def test_every_planted_error_is_rejected_for_its_reason(undone: psycopg.Connection) -> None:
    pair = _load_pair(DEV)
    planted = yaml.safe_load((Path(__file__).parent / "dirty_dev.yaml").read_text(encoding="utf-8"))
    expected: set[tuple[str, int, str, str]] = set()
    for error in planted:
        pair.plant(error["table"], error["row"], error["column"], error["value"])
        table, column = error["target"].split(".")
        expected.add((table, error["row"], column, error["code"]))

    # Work out, without the SQL, which rows fall because the row they point to is not there.
    def keys(table: str, column: str) -> list[Value]:
        position = [c.name for c in pair.source.table(table).columns].index(column)
        return [normalize(row[position], ColumnType.INTEGER) for row in pair.rows[table]]

    links = [
        ("orders", "customer_id", ("ORD_HDR", "CUST_ID"), "customers", ("CUST_MSTR", "CUST_ID")),
        ("order_items", "order_id", ("ORD_LN", "ORD_ID"), "orders", ("ORD_HDR", "ORD_ID")),
        ("order_items", "product_id", ("ORD_LN", "PROD_ID"), "products", ("PROD_MSTR", "PROD_ID")),
        ("shipments", "order_id", ("SHPMT", "ORD_ID"), "orders", ("ORD_HDR", "ORD_ID")),
        ("payments", "order_id", ("PYMT", "ORD_ID"), "orders", ("ORD_HDR", "ORD_ID")),
    ]
    for child, column, child_key, parent, parent_key in links:
        fallen = {row for table, row, _, _ in expected if table == parent}
        parents = list(enumerate(keys(*parent_key), start=1))
        loaded = {key for row, key in parents if row not in fallen}
        known = {key for _, key in parents}
        for row, key in enumerate(keys(*child_key), start=1):
            if key is not None and key not in loaded:
                code = "parent_rejected" if key in known else "parent_missing"
                expected.add((child, row, column, code))

    outcome = pair.migrate(undone)

    found = {(r.target_table, r.source_row, r.target_column, r.code) for r in outcome.rejects}
    assert found == expected
    assert len(found) == len(outcome.rejects) > len(planted)
    assert {"parent_rejected", "parent_missing"} <= {code for *_, code in found}
    source_of = {r.target: r.source for r in pair.spec.tables}
    for line in outcome.reconciliation:
        assert line.source == line.loaded + line.rejected
        if line.metric == "rows":
            assert line.source == len(pair.rows[source_of[line.target_table]])
            assert line.rejected == len(
                {row for table, row, _, _ in expected if table == line.target_table}
            )


VALUES: list[Value] = [
    *(None, "0", "-0", "007", "42.0", "-1.005", "1.005", "2.5", ".5", "5.", "+3", " 7 ", "\t8\n"),
    *("1e2", "1E-3", "1e30", "1e100", "1_000", "1,5", "NaN", "Infinity", "0x10", "\u0661"),
    *("9223372036854775807", "9223372036854775808", "-9223372036854775808", "1" * 40, "1" * 41),
    *("0." + "3" * 40, "\xa05", "true", "T", "f", "FALSE", "yes", "S", "N", "R$ 10", "$1", "%s"),
    *("2024-01-05", "2024-1-5", "2024-02-30", "0000-01-01", "0001-01-01", "9999-12-31", "\\1"),
    *("20240105", "2024-W01-1", "infinity", "now", "2024-01-05T14:30", "2024-01-05 14:30:59.9"),
    *("2024-01-05T24:00", "2024-01-05T23:59:60", "2024-01-05T10:00:00Z", "2024-01-05\n"),
    *("05/01/2024", "5/1/2024", " 05/01/2024 ", "31/02/2024", "29/02/2023", "29/02/2024"),
    *("05-01-2024", "05/13/2024", "05/01/24", "2024115", "20240105 1430", "20240105 2460"),
    *("a|b|c", "a||c", "|", " a | b ", "a", "Rua A, 10|Recife|PE", "O'Brien|x", "ação|\U0001f600"),
]

PIPELINES: list[tuple[list[Transform], ColumnType]] = [
    *(([], type_) for type_ in ColumnType),
    ([Cast(to=ColumnType.DECIMAL), Cast(to=ColumnType.INTEGER)], ColumnType.TEXT),
    ([Cast(to=ColumnType.BOOLEAN)], ColumnType.TEXT),
    ([Scale(factor=Decimal("0.01"), ndigits=2)], ColumnType.DECIMAL),
    ([Scale(factor=Decimal("0.45359237"), ndigits=3)], ColumnType.TEXT),
    ([Scale(factor=Decimal("-1"), ndigits=0)], ColumnType.TEXT),
    ([MapValues(mapping={"S": "true", "N": "false", "%s": "true"})], ColumnType.BOOLEAN),
    ([MapValues(mapping={"T": "O'Neil", "f": "\\", "$1": "$$"})], ColumnType.TEXT),
    ([ParseDate(format="%d/%m/%Y")], ColumnType.DATE),
    ([ParseDate(format="%d/%m/%Y")], ColumnType.TIMESTAMP),
    ([ParseDate(format="%Y%m%d")], ColumnType.TEXT),
    ([ParseDate(format="%Y%m%d %H%M", output="timestamp")], ColumnType.TIMESTAMP),
    ([ParseDate(format="%Y-%m-%dT%H:%M", output="timestamp")], ColumnType.TEXT),
    ([Split(separator="|", index=0)], ColumnType.TEXT),
    ([Split(separator="|", index=1)], ColumnType.TEXT),
    ([Split(separator=".", index=1), Cast(to=ColumnType.INTEGER)], ColumnType.INTEGER),
    ([Split(separator="'", index=1)], ColumnType.TEXT),
]


def _one_column(
    steps: Sequence[Transform], type_: ColumnType, inputs: Sequence[Sequence[Value]]
) -> Pair:
    """A migration that applies ``steps`` to each input row."""
    names = [f"IN{i}" for i in range(len(inputs[0]))]
    source_columns = tuple(Column(name=n, type=ColumnType.TEXT) for n in ["ID", *names])
    target_columns = (
        Column(name="id", type=ColumnType.INTEGER, nullable=False),
        Column(name="out", type=type_),
    )
    uses_input = not (steps and isinstance(steps[0], Default))
    rules = (
        ColumnRule(target="id", sources=("ID",)),
        ColumnRule(
            target="out", sources=tuple(names) if uses_input else (), transforms=tuple(steps)
        ),
    )
    return Pair(
        MigrationSpec(
            source_system="old",
            target_system="structa_parity",
            tables=(TableRule(target="t", source="T", columns=rules),),
        ),
        Schema(system="old", tables=(Table(name="T", columns=source_columns),)),
        Schema(
            system="structa_parity",
            tables=(Table(name="t", columns=target_columns, primary_key=("id",)),),
        ),
        {"T": [(str(i), *row) for i, row in enumerate(inputs, start=1)]},
    )


def _assert_same_as_python(
    connection: psycopg.Connection,
    steps: Sequence[Transform],
    type_: ColumnType,
    inputs: Sequence[Sequence[Value]],
) -> None:
    expected: dict[int, Value] = {}
    failed: list[int] = []
    for number, row in enumerate(inputs, start=1):
        given = () if steps and isinstance(steps[0], Default) else row
        try:
            expected[number] = normalize(apply_pipeline(steps, given), type_)
        except TransformError:
            failed.append(number)

    pair = _one_column(steps, type_, inputs)
    outcome = pair.migrate(connection)

    rejected = sorted({r.source_row for r in outcome.rejects})
    assert [inputs[n - 1] for n in rejected] == [inputs[n - 1] for n in failed]
    loaded = _loaded(connection, "structa_parity", pair.target.tables[0])
    assert {int(row["id"] or 0): row["out"] for row in loaded} == expected


@pytest.mark.parametrize(("steps", "type_"), PIPELINES, ids=str)
def test_sql_and_python_agree(
    undone: psycopg.Connection, steps: list[Transform], type_: ColumnType
) -> None:
    _assert_same_as_python(undone, steps, type_, [[v] for v in VALUES])


@pytest.mark.parametrize(
    ("steps", "type_"),
    [
        ([Concat(separator=" ")], ColumnType.TEXT),
        ([Concat(separator="'")], ColumnType.TEXT),
        ([Concat(separator=" "), ParseDate(format="%Y%m%d %H%M")], ColumnType.DATE),
        ([Default(value="BRL")], ColumnType.TEXT),
        ([Default(value=None)], ColumnType.TEXT),
        ([Default(value="12.50"), Scale(factor=Decimal(2))], ColumnType.DECIMAL),
    ],
    ids=str,
)
def test_sql_and_python_agree_on_several_inputs(
    undone: psycopg.Connection, steps: list[Transform], type_: ColumnType
) -> None:
    inputs: list[list[Value]] = [
        ["20240105", "1430"],
        ["Ana", None],
        [None, "Lima"],
        [None, None],
        ["O'", "\\"],
    ]
    _assert_same_as_python(undone, steps, type_, inputs)


ATTACKS = [
    "'; DROP SCHEMA structa_parity CASCADE; --",
    "$structa$; DROP SCHEMA structa_parity CASCADE; $structa$",
    "\\'; DROP SCHEMA structa_parity CASCADE; --",
    "%s %(x)s {x} :x :'x'",
    '"; DROP SCHEMA structa_parity CASCADE; --',
    "\\.",
]


def test_malicious_texts_and_values_stay_data(undone: psycopg.Connection) -> None:
    steps: list[Transform] = [MapValues(mapping={a: a for a in ATTACKS})]
    _assert_same_as_python(undone, steps, ColumnType.TEXT, [[a] for a in ATTACKS])


@pytest.mark.parametrize("attack", ATTACKS)
def test_malicious_separators_stay_data(undone: psycopg.Connection, attack: str) -> None:
    steps: list[Transform] = [Split(separator=attack, index=1)]
    _assert_same_as_python(undone, steps, ColumnType.TEXT, [[f"a{attack}b"], [attack], ["a"]])


def _schemas(connection: psycopg.Connection) -> set[str]:
    rows = connection.execute("SELECT nspname::text FROM pg_namespace WHERE nspname !~ '^pg_'")
    return {str(name) for (name,) in rows.fetchall()}


@pytest.fixture
def own_pair(database: psycopg.Connection) -> Iterator[Pair]:
    system = f"structa_test_{uuid.uuid4().hex[:12]}"
    yield _load_pair(DEV).renamed(system)
    database.execute(f'DROP SCHEMA IF EXISTS "{system}" CASCADE'.encode())
    if "structa" in _schemas(database):
        database.execute("DELETE FROM structa.rejects WHERE target_system = %s", [system])
        database.execute("DELETE FROM structa.reconciliation WHERE target_system = %s", [system])


def test_simulation_keeps_nothing(database: psycopg.Connection, own_pair: Pair) -> None:
    before = _schemas(database)

    outcome = own_pair.migrate(database, commit=False)

    assert not outcome.committed
    assert all(line.loaded > 0 for line in outcome.reconciliation if line.metric == "rows")
    assert _schemas(database) == before


def test_a_target_with_rows_is_refused_and_left_as_it_was(
    database: psycopg.Connection, own_pair: Pair
) -> None:
    customers = own_pair.target.table("customers")
    own_pair.migrate(database)
    first = _loaded(database, own_pair.target.system, customers)
    assert len(first) == 60

    with pytest.raises(MigrationError, match="already has rows"):
        own_pair.migrate(database)

    assert _loaded(database, own_pair.target.system, customers) == first


def test_a_failure_after_loading_keeps_nothing(
    database: psycopg.Connection, own_pair: Pair, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> None:
        raise MigrationError("checks failed")

    monkeypatch.setattr("structa_migrate.runner._check_with_python", broken)

    with pytest.raises(MigrationError, match="checks failed"):
        own_pair.migrate(database)

    assert own_pair.target.system not in _schemas(database)


def test_rejected_rows_are_kept_in_the_history(
    database: psycopg.Connection, own_pair: Pair
) -> None:
    own_pair.plant("CUST_MSTR", 1, "ACTV_FLG", "?")

    outcome = own_pair.migrate(database)

    stored = database.execute(
        "SELECT source_table, source_row, source_key, target_table, target_column, code "
        "FROM structa.rejects WHERE target_system = %s",
        [own_pair.target.system],
    ).fetchall()
    assert {Reject(*row) for row in stored} == set(outcome.rejects)
    assert Reject("CUST_MSTR", 1, "1", "customers", "is_active", "unmapped_code") in outcome.rejects


def test_the_python_check_catches_a_wrong_load(
    undone: psycopg.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If the SQL and the Python transforms ever disagree, nothing is kept."""

    def doubled(steps: Sequence[Transform], inputs: Sequence[Value]) -> Value:
        value = apply_pipeline(steps, inputs)
        return None if value is None else str(Decimal(value) * 2)

    monkeypatch.setattr("structa_migrate.runner.apply_pipeline", doubled)

    with pytest.raises(MigrationError, match="expected"):
        _load_pair(DEV).migrate(undone)
