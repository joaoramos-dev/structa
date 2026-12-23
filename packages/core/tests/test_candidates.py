import pytest

from structa_core.baseline import BaselineParams, score_pairs
from structa_core.candidates import CandidateParams, candidate_targets
from structa_core.schema import Column, ColumnRef, ColumnType, Schema, Table

PARAMS = BaselineParams(column_weight=0.7, table_weight=0.3, type_weight=0.0, threshold=0.5)


def table(name: str, *columns: str) -> Table:
    return Table(name=name, columns=tuple(Column(name=c, type=ColumnType.TEXT) for c in columns))


SOURCE = Schema(
    system="legacy",
    tables=(
        table("CUST_MSTR", "CUST_EMAIL_ADDR", "CUST_FST_NM", "ORD_REF"),
        table("ORD_HDR", "ORD_NBR", "ORD_TOT_AMT"),
    ),
)
TARGET = Schema(
    system="modern",
    tables=(
        table("customers", "email", "first_name"),
        table("orders", "number", "total_amount", "reference"),
        table("products", "name", "price"),
    ),
)


def ref(text: str) -> ColumnRef:
    return ColumnRef.parse(text)


def test_offers_every_column_of_the_best_tables() -> None:
    sets = candidate_targets(
        score_pairs(SOURCE, TARGET), PARAMS, CandidateParams(tables=1, columns=0)
    )
    assert sets["CUST_MSTR"] == (ref("customers.email"), ref("customers.first_name"))
    assert sets["ORD_HDR"] == (
        ref("orders.number"),
        ref("orders.total_amount"),
        ref("orders.reference"),
    )


def test_adds_the_best_columns_from_other_tables() -> None:
    sets = candidate_targets(
        score_pairs(SOURCE, TARGET), PARAMS, CandidateParams(tables=1, columns=1)
    )
    assert ref("orders.reference") in sets["CUST_MSTR"]
    assert ref("products.name") not in sets["CUST_MSTR"]


def test_keeps_target_schema_order_without_repeats() -> None:
    sets = candidate_targets(
        score_pairs(SOURCE, TARGET), PARAMS, CandidateParams(tables=2, columns=3)
    )
    for refs in sets.values():
        assert len(set(refs)) == len(refs)
        order = [
            r
            for t in TARGET.tables
            for r in (ColumnRef(table=t.name, column=c.name) for c in t.columns)
        ]
        assert list(refs) == [r for r in order if r in refs]


def test_rejects_an_empty_offer() -> None:
    with pytest.raises(ValueError, match="at least"):
        CandidateParams(tables=0, columns=0)
