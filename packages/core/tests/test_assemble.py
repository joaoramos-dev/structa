from collections.abc import Mapping
from pathlib import Path

import pytest

from structa_core.assemble import Assembly, assemble, proposed_mappings
from structa_core.etl_sql import generate
from structa_core.gold import DatasetSplit, GoldStandard, load_gold
from structa_core.migration import spec_from_gold
from structa_core.prediction import Candidate, PredictionSet, ProposedMapping, SourcePrediction
from structa_core.schema import ColumnRef, Schema
from structa_core.transforms import Concat, Default, MapValues

PAIR = Path(__file__).parents[3] / "datasets" / "dev" / "loja_a__plataforma_x"


def _schema(side: str) -> Schema:
    return Schema.model_validate_json((PAIR / f"{side}.schema.json").read_text(encoding="utf-8"))


SOURCE, TARGET = _schema("source"), _schema("target")
GOLD: GoldStandard = load_gold((PAIR / "gold.yaml").read_text(encoding="utf-8"))
DEFAULTS: Mapping[ColumnRef, Default] = {
    d.target: t for d in GOLD.target_defaults for t in d.transforms if isinstance(t, Default)
}


def ref(text: str) -> ColumnRef:
    table, column = text.split(".")
    return ColumnRef(table=table, column=column)


def perfect() -> dict[str, ProposedMapping]:
    return {
        str(m.target): ProposedMapping(
            target=m.target, sources=m.sources, transforms=m.transforms, confidence=0.9
        )
        for m in GOLD.mappings
    }


def run(proposals: dict[str, ProposedMapping]) -> Assembly:
    return assemble(list(proposals.values()), DEFAULTS, SOURCE, TARGET)


def tables(result: Assembly) -> set[str]:
    assert result.spec is not None
    return {t.target for t in result.spec.tables}


def test_perfect_proposals_give_the_gold_specification() -> None:
    result = run(perfect())

    assert result.left_out == ()
    assert result.spec is not None
    expected = {
        t.target: (t.source, {c.target: c for c in t.columns}) for t in spec_from_gold(GOLD).tables
    }
    assert {
        t.target: (t.source, {c.target: c for c in t.columns}) for t in result.spec.tables
    } == expected


def test_a_table_without_its_key_is_left_out_with_the_tables_that_need_it() -> None:
    proposals = perfect()
    del proposals["orders.id"]

    result = run(proposals)

    assert tables(result) == {"customers", "products"}
    assert "orders: table left out, nothing fills id" in result.left_out
    assert "payments: table left out, nothing fills order_id" in result.left_out


def test_an_optional_reference_is_left_out_without_losing_the_table() -> None:
    proposals = perfect()
    del proposals["products.id"]

    result = run(proposals)

    assert "order_items" in tables(result)
    assert "order_items.product_id: products is not migrated" in result.left_out


def test_columns_from_another_table_are_left_out() -> None:
    proposals = perfect()
    other = ref("PROD_MSTR.PROD_DESC")
    proposals["customers.email"] = ProposedMapping(
        target=ref("customers.email"), sources=(other,), confidence=0.99
    )
    proposals["customers.phone"] = ProposedMapping(
        target=ref("customers.phone"),
        sources=(ref("CUST_MSTR.PHN_NBR"), other),
        transforms=(Concat(),),
        confidence=0.99,
    )

    result = run(proposals)

    assert "customers.email: comes from PROD_MSTR, not CUST_MSTR" in result.left_out
    assert "customers.phone: joins columns of different tables" in result.left_out


def test_nothing_usable_gives_no_specification() -> None:
    assert assemble([], DEFAULTS, SOURCE, TARGET).spec is None


def test_links_without_transforms_become_copies_from_the_most_confident_source() -> None:
    target = ref("customers.email")

    def link(source: str, confidence: float) -> SourcePrediction:
        return SourcePrediction(
            source=ref(source),
            candidates=(Candidate(target=target, score=confidence),),
            chosen=(target,),
            confidence=confidence,
        )

    predictions = PredictionSet(
        pair="p",
        split=DatasetSplit.DEV,
        system="baseline",
        version="1",
        params={},
        predictions=(link("CUST_MSTR.PHN_NBR", 0.6), link("CUST_MSTR.CUST_EMAIL_ADDR", 0.8)),
    )

    (mapping,) = proposed_mappings(predictions)

    assert mapping.sources == (ref("CUST_MSTR.CUST_EMAIL_ADDR"),)
    assert mapping.transforms == ()


@pytest.mark.parametrize("attack", ["'; DROP SCHEMA x; --", "$structa$; DROP SCHEMA x; $structa$"])
def test_text_a_model_puts_in_a_transform_stays_quoted_in_the_sql(attack: str) -> None:
    proposals = perfect()
    proposals["customers.email"] = ProposedMapping(
        target=ref("customers.email"),
        sources=(ref("CUST_MSTR.CUST_EMAIL_ADDR"),),
        transforms=(MapValues(mapping={"a": attack}),),
        confidence=1.0,
    )
    spec = run(proposals).spec
    assert spec is not None

    load = generate(spec, SOURCE, TARGET).load

    quoted = "'" + attack.replace("'", "''") + "'"
    assert load.count("DROP SCHEMA") == load.count(quoted) > 0
