import pytest

from structa_core.baseline import (
    BaselineParams,
    column_tokens,
    name_similarity,
    predict,
    score_pairs,
    token_similarity,
    tokenize,
    type_compatibility,
)
from structa_core.gold import DatasetSplit
from structa_core.schema import Column, ColumnRef, ColumnType, Schema, Table

PARAMS = BaselineParams(column_weight=0.7, table_weight=0.2, type_weight=0.1, threshold=0.5)

SOURCE = Schema(
    system="legacy",
    tables=(
        Table(
            name="CUST_MSTR",
            columns=(
                Column(name="CUST_ID", type=ColumnType.INTEGER),
                Column(name="CUST_EMAIL_ADDR", type=ColumnType.TEXT),
                Column(name="FAX_NBR", type=ColumnType.TEXT),
            ),
        ),
    ),
)
TARGET = Schema(
    system="modern",
    tables=(
        Table(
            name="customers",
            columns=(
                Column(name="id", type=ColumnType.INTEGER),
                Column(name="email", type=ColumnType.TEXT),
                Column(name="name", type=ColumnType.TEXT),
            ),
        ),
        Table(name="orders", columns=(Column(name="id", type=ColumnType.INTEGER),)),
    ),
)


def ref(text: str) -> ColumnRef:
    return ColumnRef.parse(text)


@pytest.mark.parametrize(
    ("name", "tokens"),
    [
        ("CUST_EMAIL_ADDR", ("cust", "email", "addr")),
        ("customerId", ("customer", "id")),
        ("ADDR_LN1", ("addr", "ln", "1")),
        ("order_items", ("order", "items")),
        ("HTTPStatus", ("http", "status")),
        ("__x__", ("x",)),
    ],
)
def test_tokenize(name: str, tokens: tuple[str, ...]) -> None:
    assert tokenize(name) == tokens


def test_column_tokens_drop_the_table_prefix() -> None:
    assert column_tokens("CUST_EMAIL_ADDR", "CUST_MSTR") == ("email", "addr")
    assert column_tokens("CUST_ID", "CUST_MSTR") == ("id",)


def test_column_tokens_keep_the_name_when_everything_is_table_prefix() -> None:
    assert column_tokens("CUST", "CUST_MSTR") == ("cust",)


def test_token_similarity_is_one_for_equal_tokens() -> None:
    assert token_similarity("email", "email") == 1.0


@pytest.mark.parametrize(
    ("short", "long"), [("nbr", "number"), ("addr", "address"), ("st", "state")]
)
def test_token_similarity_recognizes_abbreviations(short: str, long: str) -> None:
    assert token_similarity(short, long) >= 0.8
    assert token_similarity(long, short) == token_similarity(short, long)


def test_token_similarity_is_low_for_unrelated_tokens() -> None:
    assert token_similarity("fax", "email") < 0.5
    # A subsequence that starts with another letter is not an abbreviation.
    assert token_similarity("dr", "address") < 0.8


def test_name_similarity_bounds() -> None:
    assert name_similarity(("email",), ("email",)) == 1.0
    assert name_similarity(("fax",), ("email",)) < 0.5
    assert name_similarity((), ("email",)) == 0.0
    a, b = ("cust", "nm"), ("customer", "name")
    assert name_similarity(a, b) == name_similarity(b, a)


def test_type_compatibility() -> None:
    assert type_compatibility(ColumnType.INTEGER, ColumnType.INTEGER) == 1.0
    assert type_compatibility(ColumnType.INTEGER, ColumnType.DECIMAL) == 0.7
    assert type_compatibility(ColumnType.DATE, ColumnType.TIMESTAMP) == 0.7
    assert type_compatibility(ColumnType.TEXT, ColumnType.DATE) == 0.4
    assert type_compatibility(ColumnType.DATE, ColumnType.TEXT) == 0.4
    assert type_compatibility(ColumnType.BOOLEAN, ColumnType.DATE) == 0.0


def test_params_weights_must_sum_to_one() -> None:
    with pytest.raises(ValueError, match="sum to 1"):
        BaselineParams(column_weight=0.5, table_weight=0.2, type_weight=0.1, threshold=0.5)
    with pytest.raises(ValueError, match="between 0 and 1"):
        BaselineParams(column_weight=1.2, table_weight=-0.2, type_weight=0.0, threshold=0.5)


def test_score_pairs_covers_every_source_and_target() -> None:
    pairs = score_pairs(SOURCE, TARGET)
    assert set(pairs) == set(SOURCE.column_refs())
    assert all(len(row) == 4 for row in pairs.values())


def test_predict_links_by_name_and_type() -> None:
    result = predict(SOURCE, TARGET, PARAMS, pair="p", split=DatasetSplit.DEV)
    email = result.by_source()[ref("CUST_MSTR.CUST_EMAIL_ADDR")]
    assert email.chosen == (ref("customers.email"),)
    assert email.confidence == email.candidates[0].score


def test_predict_uses_the_table_name_to_break_ties() -> None:
    result = predict(SOURCE, TARGET, PARAMS, pair="p", split=DatasetSplit.DEV)
    assert result.by_source()[ref("CUST_MSTR.CUST_ID")].chosen == (ref("customers.id"),)


def test_predict_says_no_match_below_the_threshold() -> None:
    result = predict(SOURCE, TARGET, PARAMS, pair="p", split=DatasetSplit.DEV)
    fax = result.by_source()[ref("CUST_MSTR.FAX_NBR")]
    assert fax.is_no_match
    assert fax.candidates  # the ranking is still reported


def test_predict_is_deterministic_and_records_its_params() -> None:
    first = predict(SOURCE, TARGET, PARAMS, pair="p", split=DatasetSplit.DEV)
    second = predict(SOURCE, TARGET, PARAMS, pair="p", split=DatasetSplit.DEV)
    assert first == second
    assert first.system == "baseline"
    assert first.params["threshold"] == 0.5
    assert all(len(p.candidates) <= PARAMS.top_k for p in first.predictions)


def test_predict_breaks_equal_scores_by_target_name() -> None:
    target = Schema(
        system="t",
        tables=(
            Table(
                name="x",
                columns=(
                    Column(name="b", type=ColumnType.TEXT),
                    Column(name="a", type=ColumnType.TEXT),
                ),
            ),
        ),
    )
    source = Schema(
        system="s", tables=(Table(name="y", columns=(Column(name="z", type=ColumnType.TEXT),)),)
    )
    result = predict(source, target, PARAMS, pair="p", split=DatasetSplit.DEV)
    candidates = result.predictions[0].candidates
    assert candidates[0].score == candidates[1].score
    assert [str(c.target) for c in candidates] == ["x.a", "x.b"]
