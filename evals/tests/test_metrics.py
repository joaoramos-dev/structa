import pytest

from structa_core.gold import GoldStandard
from structa_core.prediction import PredictionSet
from structa_evals.metrics import Proportion, breakdown, outcomes, summarize, wilson

GOLD = GoldStandard.model_validate(
    {
        "pair": "p",
        "split": "dev",
        "source_system": "s",
        "target_system": "t",
        "mappings": [
            {"target": "T.x", "sources": ["S.a"], "difficulty": "easy"},
            {
                "target": "T.y",
                "sources": ["S.b"],
                "difficulty": "hard",
                "tags": ["synonym"],
                "transforms": [{"kind": "cast", "to": "integer"}],
            },
            {"target": "T.x2", "sources": ["S.d"], "difficulty": "medium"},
            {"target": "T.y2", "sources": ["S.d"], "difficulty": "medium"},
        ],
        "no_match": [{"source": "S.c", "difficulty": "easy", "tags": ["decoy"]}],
    }
)


def predictions(*items: dict[str, object]) -> PredictionSet:
    return PredictionSet.model_validate(
        {
            "pair": "p",
            "split": "dev",
            "system": "test",
            "version": "1",
            "params": {},
            "predictions": list(items),
        }
    )


# a: right. b: wrong first choice, right answer second. c: right "no match". d: split, one
# of its targets chosen, which counts as right.
PREDICTIONS = predictions(
    {
        "source": "S.a",
        "candidates": [{"target": "T.x", "score": 0.9}],
        "chosen": ["T.x"],
        "confidence": 0.9,
    },
    {
        "source": "S.b",
        "candidates": [{"target": "T.z", "score": 0.7}, {"target": "T.y", "score": 0.6}],
        "chosen": ["T.z"],
        "confidence": 0.7,
    },
    {"source": "S.c", "candidates": [{"target": "T.x", "score": 0.4}], "confidence": 0.4},
    {
        "source": "S.d",
        "candidates": [{"target": "T.y2", "score": 0.8}],
        "chosen": ["T.y2"],
        "confidence": 0.8,
    },
)


def test_wilson_matches_the_textbook_value() -> None:
    low, high = wilson(8, 10)
    assert low == pytest.approx(0.4902, abs=1e-4)
    assert high == pytest.approx(0.9433, abs=1e-4)


def test_wilson_stays_inside_zero_and_one() -> None:
    assert wilson(0, 10)[0] == 0.0
    assert wilson(10, 10)[1] == 1.0
    assert wilson(10, 10)[0] == pytest.approx(0.7225, abs=1e-4)


def test_proportion_of_nothing_has_no_value() -> None:
    empty = Proportion(0, 0)
    assert empty.value is None
    assert empty.interval == (0.0, 1.0)
    assert empty.to_dict() == {"hits": 0, "total": 0, "value": None, "low": 0.0, "high": 1.0}


def test_proportion_to_dict_rounds() -> None:
    assert Proportion(2, 3).to_dict()["value"] == 0.6667


def test_outcomes_follow_the_gold_standard() -> None:
    result = {str(o.source): o for o in outcomes(PREDICTIONS, GOLD, accept_threshold=0.75)}
    assert result["S.a"].correct and result["S.a"].top1
    assert not result["S.b"].correct and not result["S.b"].top1 and result["S.b"].top3
    assert result["S.c"].correct and result["S.c"].top1 is None
    assert result["S.d"].correct
    assert [str(o.source) for o in outcomes(PREDICTIONS, GOLD, 0.75) if o.accepted] == [
        "S.a",
        "S.d",
    ]


def test_summary_counts_by_hand() -> None:
    metrics = summarize(outcomes(PREDICTIONS, GOLD, accept_threshold=0.75))
    assert metrics.accuracy == Proportion(3, 4)
    assert metrics.top1 == Proportion(2, 3)
    assert metrics.top3 == Proportion(3, 3)
    assert metrics.link_precision == Proportion(2, 3)
    assert metrics.link_coverage == Proportion(2, 3)
    assert metrics.no_match_precision == Proportion(1, 1)
    assert metrics.no_match_recall == Proportion(1, 1)
    assert metrics.auto_share == Proportion(2, 4)
    assert metrics.auto_precision == Proportion(2, 2)


def test_breakdown_by_category_difficulty_and_tag() -> None:
    results = outcomes(PREDICTIONS, GOLD, accept_threshold=0.75)
    by_category = breakdown(results, lambda o: [o.category.value])
    assert by_category["split"].accuracy == Proportion(1, 1)
    assert by_category["transform"].accuracy == Proportion(0, 1)
    assert by_category["no_match"].accuracy == Proportion(1, 1)
    by_tag = breakdown(results, lambda o: sorted(o.tags))
    assert set(by_tag) == {"decoy", "synonym"}
    assert list(breakdown(results, lambda o: [o.difficulty.value])) == ["easy", "hard", "medium"]


def test_every_annotated_source_needs_a_prediction() -> None:
    partial = predictions(PREDICTIONS.predictions[0].model_dump(mode="json"))
    with pytest.raises(ValueError, match="no prediction for"):
        outcomes(partial, GOLD, accept_threshold=0.75)


def test_predictions_for_unknown_sources_are_rejected() -> None:
    extra = predictions(
        *(p.model_dump(mode="json") for p in PREDICTIONS.predictions),
        {"source": "S.zz", "confidence": 0.0},
    )
    with pytest.raises(ValueError, match="not in the gold standard"):
        outcomes(extra, GOLD, accept_threshold=0.75)
