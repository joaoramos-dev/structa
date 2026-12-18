"""Choose the baseline's weights and thresholds on the dev split only (ADR 0004)."""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass

from structa_core.baseline import BaselineParams, ScoredPairs, predict_from_pairs
from structa_core.gold import DatasetSplit, GoldStandard
from structa_core.prediction import PredictionSet
from structa_evals.metrics import Proportion, outcomes, summarize

# Grid in hundredths, so every value is an exact two-decimal number.
COLUMN_WEIGHTS = range(20, 100, 10)
TABLE_WEIGHTS = range(0, 80, 10)
THRESHOLDS = range(30, 92, 2)
ACCEPT_LEVELS = range(50, 101)

# Auto-approval policy: the lowest confidence at which dev precision reaches 95%,
# backed by at least five decisions. Otherwise nothing is approved automatically.
MIN_PRECISION = 0.95
MIN_ACCEPTED = 5


def _grid() -> list[tuple[float, float, float]]:
    weights = []
    for column in COLUMN_WEIGHTS:
        for table in TABLE_WEIGHTS:
            if column + table <= 100:
                weights.append((column / 100, table / 100, (100 - column - table) / 100))
    return weights


def with_threshold(predictions: PredictionSet, threshold: float) -> PredictionSet:
    """Same ranking, new decision: choose the top candidate when it reaches the threshold."""
    updated = []
    for p in predictions.predictions:
        keep = bool(p.candidates) and p.candidates[0].score >= threshold
        chosen = (p.candidates[0].target,) if keep else ()
        updated.append(p.model_copy(update={"chosen": chosen}))
    return predictions.model_copy(
        update={
            "predictions": tuple(updated),
            "params": {**predictions.params, "threshold": threshold},
        }
    )


def choose_accept_threshold(
    decisions: Iterable[tuple[float, bool]],
    *,
    min_precision: float = MIN_PRECISION,
    min_accepted: int = MIN_ACCEPTED,
) -> float:
    """Lowest level whose accepted decisions (confidence, correct) are precise enough."""
    items = list(decisions)
    for level in ACCEPT_LEVELS:
        threshold = level / 100
        accepted = [correct for confidence, correct in items if confidence >= threshold]
        if len(accepted) >= min_accepted and sum(accepted) / len(accepted) >= min_precision:
            return threshold
    return 1.0


@dataclass(frozen=True)
class Calibration:
    params: BaselineParams
    accept_threshold: float
    pairs: tuple[str, ...]
    dev_accuracy: Proportion
    dev_top1: Proportion

    def to_json(self) -> str:
        data = {
            "params": asdict(self.params),
            "accept_threshold": self.accept_threshold,
            "pairs": list(self.pairs),
            "dev_accuracy": asdict(self.dev_accuracy),
            "dev_top1": asdict(self.dev_top1),
            "policy": {
                "objective": "dev accuracy, then dev top-1",
                "auto_approval": f"lowest confidence with dev precision >= {MIN_PRECISION} "
                f"over at least {MIN_ACCEPTED} decisions",
            },
        }
        return json.dumps(data, indent=2) + "\n"

    @classmethod
    def from_json(cls, text: str) -> Calibration:
        data = json.loads(text)
        return cls(
            params=BaselineParams(**data["params"]),
            accept_threshold=data["accept_threshold"],
            pairs=tuple(data["pairs"]),
            dev_accuracy=Proportion(**data["dev_accuracy"]),
            dev_top1=Proportion(**data["dev_top1"]),
        )


def calibrate(data: Sequence[tuple[GoldStandard, ScoredPairs]]) -> Calibration:
    """Grid search over weights and the no-match threshold, scored on dev pairs."""
    for gold, _ in data:
        if gold.split is not DatasetSplit.DEV:
            raise ValueError(f"calibration runs only on dev; {gold.pair} is {gold.split.value}")

    best: tuple[tuple[int, int], BaselineParams] | None = None
    for column, table, kind in _grid():
        ranked = [
            (
                gold,
                predict_from_pairs(
                    pairs,
                    BaselineParams(
                        column_weight=column, table_weight=table, type_weight=kind, threshold=0.0
                    ),
                    pair=gold.pair,
                    split=gold.split,
                ),
            )
            for gold, pairs in data
        ]
        for level in THRESHOLDS:
            threshold = level / 100
            results = [
                o
                for gold, predictions in ranked
                for o in outcomes(with_threshold(predictions, threshold), gold, 1.0)
            ]
            metrics = summarize(results)
            key = (metrics.accuracy.hits, metrics.top1.hits)
            if best is None or key > best[0]:
                best = (
                    key,
                    BaselineParams(
                        column_weight=column,
                        table_weight=table,
                        type_weight=kind,
                        threshold=threshold,
                    ),
                )
    if best is None:
        raise ValueError("no dev pairs to calibrate on")

    params = best[1]
    results = [
        o
        for gold, pairs in data
        for o in outcomes(
            predict_from_pairs(pairs, params, pair=gold.pair, split=gold.split), gold, 1.0
        )
    ]
    metrics = summarize(results)
    accept = choose_accept_threshold((o.confidence, o.correct) for o in results if o.chosen)
    return Calibration(
        params=params,
        accept_threshold=accept,
        pairs=tuple(gold.pair for gold, _ in data),
        dev_accuracy=metrics.accuracy,
        dev_top1=metrics.top1,
    )
