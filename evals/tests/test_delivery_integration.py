"""Delivery measured on a real PostgreSQL. Run with `uv run pytest -m integration`."""

import os
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

from structa_core.migration import spec_from_gold
from structa_datagen.dataset import LoadedPair, load_pair
from structa_datagen.pairs import PAIRS
from structa_evals.delivery import SCRATCH_SYSTEM, measure

pytestmark = pytest.mark.integration

DATASETS = Path(__file__).resolve().parents[2] / "datasets"


@pytest.fixture(scope="module")
def connection() -> Iterator[psycopg.Connection]:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5, autocommit=True) as opened:
        yield opened


@pytest.fixture(scope="module")
def dev() -> LoadedPair:
    return load_pair(DATASETS, next(p for p in PAIRS if p.split == "dev"))


def test_the_gold_mapping_delivers_everything_and_leaves_nothing_behind(
    connection: psycopg.Connection, dev: LoadedPair
) -> None:
    result = measure(connection, spec_from_gold(dev.gold), dev)

    assert result.failure is None
    for part in (result.rows, result.cells, result.tables):
        assert part.hits == part.total > 0
    found = connection.execute("SELECT to_regnamespace(%s)", [SCRATCH_SYSTEM]).fetchone()
    assert found == (None,)


def test_one_missing_column_spoils_its_rows_but_only_its_cells(
    connection: psycopg.Connection, dev: LoadedPair
) -> None:
    spec = spec_from_gold(dev.gold)
    customers = next(t for t in spec.tables if t.target == "customers")
    kept = tuple(c for c in customers.columns if c.target != "email")
    damaged = customers.model_copy(update={"columns": kept})
    tables = tuple(damaged if t.target == "customers" else t for t in spec.tables)

    result = measure(connection, spec.model_copy(update={"tables": tables}), dev)

    lost = sum(row["email"] is not None for row in dev.target_rows["customers"])
    assert lost > 0
    assert result.rows.total - result.rows.hits == lost
    assert result.cells.total - result.cells.hits == lost


def test_no_specification_delivers_nothing(connection: psycopg.Connection, dev: LoadedPair) -> None:
    result = measure(connection, None, dev)

    assert result.rows.hits == result.cells.hits == 0
    assert result.failure is not None
