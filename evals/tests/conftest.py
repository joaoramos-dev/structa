from collections.abc import Callable

import pytest

from structa_core.gold import GoldStandard
from structa_core.prediction import PredictionSet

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


@pytest.fixture
def gold() -> GoldStandard:
    return GOLD


@pytest.fixture
def sample() -> PredictionSet:
    return PREDICTIONS


@pytest.fixture
def make_predictions() -> Callable[..., PredictionSet]:
    return predictions
