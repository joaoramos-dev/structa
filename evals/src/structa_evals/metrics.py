"""Metrics of a PredictionSet against a gold standard (ADR 0004).

The unit is the source column. Every proportion carries a 95% Wilson interval, because
the samples are small (about a hundred columns per split).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, fields

from structa_core.gold import Category, Difficulty, GoldStandard
from structa_core.prediction import PredictionSet
from structa_core.schema import ColumnRef

Z95 = 1.959963984540054


def wilson(hits: int, total: int, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion. (0, 1) when total is 0."""
    if total == 0:
        return (0.0, 1.0)
    p = hits / total
    z2 = z * z
    denominator = 1 + z2 / total
    center = (p + z2 / (2 * total)) / denominator
    margin = z * math.sqrt(p * (1 - p) / total + z2 / (4 * total * total)) / denominator
    # The bounds are exactly 0 and 1 at the edges; floating point can miss them by 1 ulp.
    low = 0.0 if hits == 0 else max(0.0, center - margin)
    high = 1.0 if hits == total else min(1.0, center + margin)
    return (low, high)


@dataclass(frozen=True)
class Proportion:
    hits: int
    total: int

    @property
    def value(self) -> float | None:
        return self.hits / self.total if self.total else None

    @property
    def interval(self) -> tuple[float, float]:
        return wilson(self.hits, self.total)

    def to_dict(self) -> dict[str, int | float | None]:
        low, high = self.interval
        value = self.value
        return {
            "hits": self.hits,
            "total": self.total,
            "value": None if value is None else round(value, 4),
            "low": round(low, 4),
            "high": round(high, 4),
        }


def _count(flags: Iterable[bool]) -> Proportion:
    items = list(flags)
    return Proportion(sum(items), len(items))


@dataclass(frozen=True)
class SourceOutcome:
    source: ColumnRef
    gold: frozenset[ColumnRef]
    chosen: tuple[ColumnRef, ...]
    ranked: tuple[ColumnRef, ...]
    confidence: float
    category: Category
    difficulty: Difficulty
    tags: frozenset[str]
    accepted: bool

    @property
    def has_match(self) -> bool:
        return bool(self.gold)

    @property
    def correct(self) -> bool:
        """Right decision: no match when there is none, else only gold targets chosen."""
        if not self.gold:
            return not self.chosen
        return bool(self.chosen) and set(self.chosen) <= self.gold

    @property
    def top1(self) -> bool | None:
        """Is the best-ranked candidate a gold target? None for no-match columns."""
        if not self.gold:
            return None
        return bool(self.ranked) and self.ranked[0] in self.gold

    @property
    def top3(self) -> bool | None:
        if not self.gold:
            return None
        return any(t in self.gold for t in self.ranked[:3])


def outcomes(
    predictions: PredictionSet, gold: GoldStandard, accept_threshold: float
) -> list[SourceOutcome]:
    """Pair every annotated source column with its prediction, sorted by source."""
    expected = gold.targets_by_source()
    by_source = predictions.by_source()
    missing = sorted(str(s) for s in expected if s not in by_source)
    if missing:
        raise ValueError(f"no prediction for {missing}")
    unknown = sorted(str(s) for s in by_source if s not in expected)
    if unknown:
        raise ValueError(f"predictions for sources not in the gold standard: {unknown}")

    categories = gold.source_categories()
    difficulty = gold.source_difficulty()
    tags = gold.source_tags()
    result = []
    for source in sorted(expected, key=str):
        prediction = by_source[source]
        result.append(
            SourceOutcome(
                source=source,
                gold=expected[source],
                chosen=prediction.chosen,
                ranked=tuple(c.target for c in prediction.candidates),
                confidence=prediction.confidence,
                category=categories[source],
                difficulty=difficulty[source],
                tags=tags.get(source, frozenset()),
                accepted=bool(prediction.chosen) and prediction.confidence >= accept_threshold,
            )
        )
    return result


@dataclass(frozen=True)
class Metrics:
    accuracy: Proportion
    top1: Proportion
    top3: Proportion
    link_precision: Proportion
    link_coverage: Proportion
    no_match_precision: Proportion
    no_match_recall: Proportion
    auto_share: Proportion
    auto_precision: Proportion

    def to_dict(self) -> dict[str, dict[str, int | float | None]]:
        return {f.name: getattr(self, f.name).to_dict() for f in fields(self)}


def summarize(results: list[SourceOutcome]) -> Metrics:
    matched = [o for o in results if o.has_match]
    linked = [o for o in results if o.chosen]
    said_none = [o for o in results if not o.chosen]
    unmatched = [o for o in results if not o.has_match]
    accepted = [o for o in results if o.accepted]
    return Metrics(
        accuracy=_count(o.correct for o in results),
        top1=_count(bool(o.top1) for o in matched),
        top3=_count(bool(o.top3) for o in matched),
        link_precision=_count(o.correct for o in linked),
        link_coverage=_count(o.correct for o in matched),
        no_match_precision=_count(o.correct for o in said_none),
        no_match_recall=_count(o.correct for o in unmatched),
        auto_share=_count(o.accepted for o in results),
        auto_precision=_count(o.correct for o in accepted),
    )


def breakdown(
    results: list[SourceOutcome], key: Callable[[SourceOutcome], Iterable[str]]
) -> dict[str, Metrics]:
    """Metrics per group, groups sorted by name. A column may fall in several groups."""
    groups: dict[str, list[SourceOutcome]] = {}
    for outcome in results:
        for name in key(outcome):
            groups.setdefault(name, []).append(outcome)
    return {name: summarize(groups[name]) for name in sorted(groups)}
