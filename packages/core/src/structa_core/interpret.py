"""From the model's answer to a validated mapping specification (ADR 0006).

Nothing the model says is trusted: ids must exist, transforms must parse in the closed
vocabulary, and every proposal runs on the source samples before it can be approved.
Anything invalid becomes "no match" and is logged as an issue, never silently repaired.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import TypeAdapter, ValidationError

from structa_core.prediction import Candidate, ProposedMapping, SourcePrediction
from structa_core.prompt import MappingRequest, Rows, StepAnswer, TableAnswer
from structa_core.schema import ColumnRef, Schema
from structa_core.transforms import Concat, Transform, TransformError, apply_pipeline, normalize

_TRANSFORM: TypeAdapter[Transform] = TypeAdapter(Transform)

_FIELDS: dict[str, tuple[str, ...]] = {
    "identity": (),
    "cast": ("to",),
    "scale": ("factor", "ndigits"),
    "map_values": ("mapping",),
    "parse_date": ("format", "output"),
    "concat": ("separator",),
    "split": ("separator", "index"),
}


@dataclass(frozen=True)
class Interpretation:
    mappings: tuple[ProposedMapping, ...]
    unmatched: dict[ColumnRef, float]
    issues: tuple[str, ...]


def _transform(step: StepAnswer) -> Transform:
    data: dict[str, Any] = {"kind": step.kind}
    for field in _FIELDS[step.kind]:
        if field == "mapping":
            codes = [pair.source_code for pair in step.mapping]
            if len(set(codes)) != len(codes):
                raise ValueError("map_values repeats a code")
            data["mapping"] = {p.source_code: p.target_value for p in step.mapping}
        else:
            data[field] = getattr(step, field)
    # The reviewer approves what the file shows, so nothing in it may be invisible.
    texts = [
        step.separator,
        step.format,
        *(t for p in step.mapping for t in (p.source_code, p.target_value)),
    ]
    if not all(text.isprintable() for text in texts):
        raise ValueError("invisible characters")
    return _TRANSFORM.validate_python(data)


def _clamp(value: float, label: str, issues: list[str]) -> float:
    if 0.0 <= value <= 1.0:
        return value
    issues.append(f"{label}: confidence {value} outside 0..1, clamped")
    return min(max(value, 0.0), 1.0)


def interpret(answer: TableAnswer, request: MappingRequest) -> Interpretation:
    issues: list[str] = []
    proposals: dict[ColumnRef, ProposedMapping] = {}
    for item in answer.mappings:
        target = request.target_ids.get(item.target)
        if target is None:
            issues.append(f"unknown target id {item.target!r}; mapping dropped")
            continue
        sources = []
        for source_id in item.sources:
            source = request.source_ids.get(source_id)
            if source is None:
                issues.append(f"{target}: unknown source id {source_id!r} ignored")
            elif source not in sources:
                sources.append(source)
        if not sources:
            issues.append(f"{target}: no valid source; mapping dropped")
            continue
        try:
            transforms = tuple(_transform(step) for step in item.steps)
        except (ValidationError, ValueError) as exc:
            reason = str(exc).splitlines()[0]
            issues.append(f"{target}: invalid transform ({reason}); mapping dropped")
            continue
        if any(isinstance(t, Concat) for t in transforms[1:]):
            issues.append(f"{target}: concat must be the first step; mapping dropped")
            continue
        if len(sources) > 1 and not (transforms and isinstance(transforms[0], Concat)):
            issues.append(f"{target}: several sources need concat first; mapping dropped")
            continue
        proposal = ProposedMapping(
            target=target,
            sources=tuple(sources),
            transforms=transforms,
            confidence=_clamp(item.confidence, str(target), issues),
        )
        previous = proposals.get(target)
        if previous is not None:
            issues.append(f"{target}: proposed more than once; kept the most confident")
            if previous.confidence >= proposal.confidence:
                continue
        proposals[target] = proposal

    mapped = {s for p in proposals.values() for s in p.sources}
    unmatched: dict[ColumnRef, float] = {}
    for rest in answer.unmatched:
        source = request.source_ids.get(rest.source)
        if source is None:
            issues.append(f"unknown source id {rest.source!r} in unmatched; ignored")
        elif source in mapped:
            issues.append(f"{source}: both mapped and unmatched; kept the mapping")
        else:
            unmatched[source] = _clamp(rest.confidence, str(source), issues)
    for source in request.source_ids.values():
        if source not in mapped and source not in unmatched:
            issues.append(f"{source}: omitted by the model; treated as no match")
            unmatched[source] = 0.0
    return Interpretation(
        mappings=tuple(proposals.values()), unmatched=unmatched, issues=tuple(issues)
    )


def _first_failure(mapping: ProposedMapping, rows: Rows, target_schema: Schema) -> str | None:
    target_type = target_schema.column(mapping.target).type
    for row in rows:
        inputs = [row.get(source.column) for source in mapping.sources]
        try:
            normalize(apply_pipeline(mapping.transforms, inputs), target_type)
        except TransformError as exc:
            return str(exc)
    return None


def check_against_samples(
    mappings: Sequence[ProposedMapping],
    source_rows: Mapping[str, Rows],
    target_schema: Schema,
) -> tuple[tuple[ProposedMapping, ...], tuple[str, ...]]:
    """Run each proposal on the source rows; one that fails keeps its link at confidence 0.

    The link may still be right, so it stays for the reviewer, but a specification that
    cannot load the sample data must never be approved automatically.
    """
    checked: list[ProposedMapping] = []
    issues: list[str] = []
    for mapping in mappings:
        rows = source_rows.get(mapping.sources[0].table, [])
        failure = _first_failure(mapping, rows, target_schema)
        if failure is None:
            checked.append(mapping)
        else:
            issues.append(f"{mapping.target}: fails on the samples ({failure}); needs review")
            checked.append(mapping.model_copy(update={"confidence": 0.0}))
    return tuple(checked), tuple(issues)


def to_predictions(
    mappings: Sequence[ProposedMapping],
    unmatched: Mapping[ColumnRef, float],
    sources: Sequence[ColumnRef],
) -> tuple[SourcePrediction, ...]:
    links: dict[ColumnRef, list[tuple[float, ColumnRef]]] = defaultdict(list)
    for mapping in mappings:
        for source in mapping.sources:
            links[source].append((mapping.confidence, mapping.target))
    predictions = []
    for source in sources:
        ranked = sorted(links.get(source, []), key=lambda s: (-s[0], str(s[1])))
        if ranked:
            predictions.append(
                SourcePrediction(
                    source=source,
                    candidates=tuple(Candidate(target=t, score=c) for c, t in ranked),
                    chosen=tuple(t for _, t in ranked),
                    confidence=ranked[0][0],
                )
            )
        else:
            predictions.append(
                SourcePrediction(source=source, confidence=unmatched.get(source, 0.0))
            )
    return tuple(predictions)
