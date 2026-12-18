import pytest

from structa_core.baseline import BaselineParams, predict_from_pairs, score_pairs
from structa_core.gold import DatasetSplit, GoldStandard
from structa_core.schema import Column, ColumnType, Schema, Table
from structa_evals.calibrate import (
    Calibration,
    calibrate,
    choose_accept_threshold,
    with_threshold,
)
from structa_evals.metrics import outcomes, summarize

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
            ),
        ),
    ),
)


def gold(split: str) -> GoldStandard:
    return GoldStandard.model_validate(
        {
            "pair": "p",
            "split": split,
            "source_system": "legacy",
            "target_system": "modern",
            "mappings": [
                {"target": "customers.id", "sources": ["CUST_MSTR.CUST_ID"], "difficulty": "easy"},
                {
                    "target": "customers.email",
                    "sources": ["CUST_MSTR.CUST_EMAIL_ADDR"],
                    "difficulty": "easy",
                },
            ],
            "no_match": [{"source": "CUST_MSTR.FAX_NBR", "difficulty": "easy"}],
        }
    )


def test_calibration_refuses_the_test_split() -> None:
    with pytest.raises(ValueError, match="only on dev"):
        calibrate([(gold("test"), score_pairs(SOURCE, TARGET))])


def test_calibration_finds_parameters_that_get_everything_right() -> None:
    result = calibrate([(gold("dev"), score_pairs(SOURCE, TARGET))])
    predictions = predict_from_pairs(
        score_pairs(SOURCE, TARGET), result.params, pair="p", split=DatasetSplit.DEV
    )
    metrics = summarize(outcomes(predictions, gold("dev"), result.accept_threshold))
    assert metrics.accuracy.hits == 3
    assert result.dev_accuracy == metrics.accuracy


def test_calibration_is_deterministic() -> None:
    data = [(gold("dev"), score_pairs(SOURCE, TARGET))]
    assert calibrate(data) == calibrate(data)


def test_with_threshold_only_changes_the_decision() -> None:
    params = BaselineParams(column_weight=0.7, table_weight=0.2, type_weight=0.1, threshold=0.0)
    ranked = predict_from_pairs(
        score_pairs(SOURCE, TARGET), params, pair="p", split=DatasetSplit.DEV
    )
    strict = with_threshold(ranked, 1.0)
    for before, after in zip(ranked.predictions, strict.predictions, strict=True):
        assert before.candidates == after.candidates
        assert after.chosen == (() if after.confidence < 1.0 else before.chosen)
    assert strict.params["threshold"] == 1.0


def test_accept_threshold_is_the_lowest_level_with_high_precision() -> None:
    decisions = [
        (0.95, True),
        (0.9, True),
        (0.85, True),
        (0.8, True),
        (0.75, True),
        (0.7, False),
        (0.6, True),
    ]
    assert choose_accept_threshold(decisions, min_precision=0.95, min_accepted=5) == 0.71
    # Not enough confident decisions: nothing is approved automatically.
    assert choose_accept_threshold(decisions, min_precision=0.95, min_accepted=6) == 1.0


def test_calibration_round_trips_through_json() -> None:
    result = calibrate([(gold("dev"), score_pairs(SOURCE, TARGET))])
    assert Calibration.from_json(result.to_json()) == result
    assert result.to_json().endswith("\n")
