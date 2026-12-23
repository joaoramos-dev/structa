"""Metrics of the mapping specification: transforms and candidate coverage (ADR 0006).

A transform is right when it produces the same values as the gold transform on every
source sample row, compared after normalizing to the target type. Equivalent pipelines
written differently (scale 0.010 vs 0.01, t/f vs true/false) count as right; one that
fails on a sample counts as wrong.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from structa_core.gold import ColumnMapping, GoldStandard
from structa_core.prediction import PredictionSet, ProposedMapping
from structa_core.schema import ColumnRef, ColumnType, Schema
from structa_core.transforms import TransformError, Value, apply_pipeline, normalize
from structa_evals.metrics import Proportion

Rows = Sequence[Mapping[str, Value]]


@dataclass(frozen=True)
class SpecMetrics:
    spec_accuracy: Proportion  # link and transform right, over every gold mapping
    transform_accuracy: Proportion  # transform right, over gold mappings linked right


def _output(
    sources: Sequence[ColumnRef],
    steps: ColumnMapping | ProposedMapping,
    row: Mapping[str, Value],
    target_type: ColumnType,
) -> Value:
    return normalize(
        apply_pipeline(steps.transforms, [row.get(s.column) for s in sources]), target_type
    )


def _same_values(
    gold: ColumnMapping, proposed: ProposedMapping, rows: Rows, target_type: ColumnType
) -> bool:
    for row in rows:
        expected = _output(gold.sources, gold, row, target_type)
        try:
            actual = _output(proposed.sources, proposed, row, target_type)
        except TransformError:
            return False
        if actual != expected:
            return False
    return True


def _linked(
    mappings: Sequence[ProposedMapping], gold: GoldStandard
) -> list[tuple[ColumnMapping, ProposedMapping]]:
    proposed = {m.target: m for m in mappings}
    return [
        (mapping, candidate)
        for mapping in gold.mappings
        if (candidate := proposed.get(mapping.target)) is not None
        and set(candidate.sources) == set(mapping.sources)
    ]


def right_targets(
    mappings: Sequence[ProposedMapping],
    gold: GoldStandard,
    source_rows: Mapping[str, Rows],
    target_schema: Schema,
) -> frozenset[ColumnRef]:
    """Targets with the right sources and the right values."""
    return frozenset(
        mapping.target
        for mapping, candidate in _linked(mappings, gold)
        if _same_values(
            mapping,
            candidate,
            source_rows.get(mapping.sources[0].table, []),
            target_schema.column(mapping.target).type,
        )
    )


def spec_metrics(
    predictions: PredictionSet,
    gold: GoldStandard,
    source_rows: Mapping[str, Rows],
    target_schema: Schema,
) -> SpecMetrics:
    right = len(right_targets(predictions.mappings, gold, source_rows, target_schema))
    return SpecMetrics(
        spec_accuracy=Proportion(right, len(gold.mappings)),
        transform_accuracy=Proportion(right, len(_linked(predictions.mappings, gold))),
    )


def candidate_coverage(
    offered: Mapping[str, Sequence[ColumnRef]], gold: GoldStandard
) -> Proportion:
    """Gold mappings whose target was offered for their source table."""
    hits = sum(
        mapping.target in set(offered.get(mapping.sources[0].table, ()))
        for mapping in gold.mappings
    )
    return Proportion(hits, len(gold.mappings))
