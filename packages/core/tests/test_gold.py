import textwrap

import pytest
from pydantic import ValidationError

from structa_core.gold import (
    Category,
    Difficulty,
    GoldStandard,
    check_minimums,
    load_gold,
    validate_against,
)
from structa_core.schema import Column, ColumnRef, ColumnType, Schema, Table

SOURCE = Schema(
    system="legacy",
    tables=(
        Table(
            name="CUST",
            columns=(
                Column(name="CUST_ID", type=ColumnType.INTEGER, nullable=False),
                Column(name="FST_NM", type=ColumnType.TEXT),
                Column(name="LST_NM", type=ColumnType.TEXT),
                Column(name="ADDR", type=ColumnType.TEXT),
                Column(name="BAL_CENTS", type=ColumnType.INTEGER),
                Column(name="FLAG_X", type=ColumnType.TEXT),
            ),
            primary_key=("CUST_ID",),
        ),
    ),
)

TARGET = Schema(
    system="modern",
    tables=(
        Table(
            name="customers",
            columns=(
                Column(name="id", type=ColumnType.INTEGER, nullable=False),
                Column(name="full_name", type=ColumnType.TEXT),
                Column(name="street", type=ColumnType.TEXT),
                Column(name="city", type=ColumnType.TEXT),
                Column(name="balance", type=ColumnType.DECIMAL),
                Column(name="currency", type=ColumnType.TEXT, nullable=False),
                Column(name="nickname", type=ColumnType.TEXT),
            ),
            primary_key=("id",),
        ),
    ),
)

GOLD_YAML = textwrap.dedent(
    """
    pair: legacy__modern
    split: dev
    source_system: legacy
    target_system: modern
    mappings:
      - target: customers.id
        sources: [CUST.CUST_ID]
        difficulty: easy
      - target: customers.full_name
        sources: [CUST.FST_NM, CUST.LST_NM]
        transforms: [{kind: concat, separator: " "}]
        difficulty: medium
      - target: customers.street
        sources: [CUST.ADDR]
        transforms: [{kind: split, separator: "|", index: 0}]
        difficulty: hard
      - target: customers.city
        sources: [CUST.ADDR]
        transforms: [{kind: split, separator: "|", index: 1}]
        difficulty: medium
      - target: customers.balance
        sources: [CUST.BAL_CENTS]
        transforms: [{kind: scale, factor: "0.01"}]
        difficulty: medium
        tags: [units]
    no_match:
      - source: CUST.FLAG_X
        difficulty: easy
        tags: [decoy]
        note: internal flag with no business meaning
    target_defaults:
      - target: customers.currency
        transforms: [{kind: default, value: BRL}]
    """
)


def _gold() -> GoldStandard:
    return load_gold(GOLD_YAML)


def _ref(text: str) -> ColumnRef:
    return ColumnRef.parse(text)


def test_loads_and_validates_against_both_schemas() -> None:
    assert validate_against(_gold(), SOURCE, TARGET) == []


def test_source_categories_are_derived_from_the_mappings() -> None:
    categories = _gold().source_categories()

    assert categories == {
        _ref("CUST.CUST_ID"): Category.DIRECT,
        _ref("CUST.FST_NM"): Category.MERGE,
        _ref("CUST.LST_NM"): Category.MERGE,
        _ref("CUST.ADDR"): Category.SPLIT,
        _ref("CUST.BAL_CENTS"): Category.TRANSFORM,
        _ref("CUST.FLAG_X"): Category.NO_MATCH,
    }


def test_split_source_takes_the_hardest_difficulty() -> None:
    assert _gold().source_difficulty()[_ref("CUST.ADDR")] is Difficulty.HARD


def test_source_tags_are_collected() -> None:
    tags = _gold().source_tags()

    assert tags[_ref("CUST.BAL_CENTS")] == frozenset({"units"})
    assert tags[_ref("CUST.FLAG_X")] == frozenset({"decoy"})


def test_gold_targets_per_source() -> None:
    targets = _gold().targets_by_source()

    assert targets[_ref("CUST.ADDR")] == frozenset(
        {_ref("customers.street"), _ref("customers.city")}
    )
    assert targets[_ref("CUST.FLAG_X")] == frozenset()


def test_uncovered_source_column_is_reported() -> None:
    gold = _gold()
    trimmed = gold.model_copy(update={"no_match": ()})

    errors = validate_against(trimmed, SOURCE, TARGET)

    assert errors == ["source column not annotated: CUST.FLAG_X"]


def test_required_target_without_mapping_or_default_is_reported() -> None:
    gold = _gold().model_copy(update={"target_defaults": ()})

    assert validate_against(gold, SOURCE, TARGET) == [
        "required target column not filled: customers.currency"
    ]


def test_unknown_columns_are_reported() -> None:
    text = GOLD_YAML.replace("sources: [CUST.CUST_ID]", "sources: [CUST.NOPE]")

    errors = validate_against(load_gold(text), SOURCE, TARGET)

    assert "unknown source column: CUST.NOPE" in errors


def test_system_names_must_match_the_schemas() -> None:
    gold = _gold().model_copy(update={"source_system": "other"})

    assert "source system is legacy, gold says other" in validate_against(gold, SOURCE, TARGET)


def test_same_target_twice_is_rejected() -> None:
    text = GOLD_YAML.replace("target: customers.city", "target: customers.street")
    with pytest.raises(ValidationError, match="more than once"):
        load_gold(text)


def test_column_both_mapped_and_unmatched_is_rejected() -> None:
    text = GOLD_YAML.replace("source: CUST.FLAG_X", "source: CUST.CUST_ID")
    with pytest.raises(ValidationError, match="both mapped and no_match"):
        load_gold(text)


def test_sources_must_come_from_one_table() -> None:
    text = GOLD_YAML.replace("[CUST.FST_NM, CUST.LST_NM]", "[CUST.FST_NM, OTHER.LST_NM]")
    with pytest.raises(ValidationError, match="one table"):
        load_gold(text)


def test_several_sources_need_concat_first() -> None:
    text = GOLD_YAML.replace('[{kind: concat, separator: " "}]', "[]")
    with pytest.raises(ValidationError, match="concat"):
        load_gold(text)


def test_default_is_not_allowed_inside_a_mapping() -> None:
    text = GOLD_YAML.replace(
        'transforms: [{kind: scale, factor: "0.01"}]', "transforms: [{kind: default, value: x}]"
    )
    with pytest.raises(ValidationError, match="default"):
        load_gold(text)


def test_target_default_must_start_with_default() -> None:
    text = GOLD_YAML.replace("[{kind: default, value: BRL}]", "[{kind: identity}]")
    with pytest.raises(ValidationError, match="default"):
        load_gold(text)


def test_minimums_report_shortfalls() -> None:
    errors = check_minimums(
        _gold(),
        categories={Category.NO_MATCH: 2, Category.SPLIT: 1},
        tags={"decoy": 1, "units": 3},
    )

    assert errors == [
        "category no_match: 1 source columns, need at least 2",
        "tag units: 1 source columns, need at least 3",
    ]


def test_round_trip_through_yaml_text() -> None:
    gold = _gold()

    assert load_gold(gold.to_yaml()) == gold
