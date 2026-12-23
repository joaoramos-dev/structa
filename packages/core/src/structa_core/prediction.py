"""Mapping predictions: what any mapper (baseline, LLM, agent) returns for evaluation.

The unit is the source column, as in the gold standard. Each prediction ranks candidate
target columns and states a decision: the targets it proposes (empty means "no match").
Mappers that also propose how to fill each target (the LLM, from Phase 3 on) add
``mappings``: a target-centric specification in the closed transform vocabulary.
"""

from __future__ import annotations

from itertools import pairwise
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from structa_core.gold import DatasetSplit, Ref
from structa_core.schema import ColumnRef, Identifier
from structa_core.transforms import Transform


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Candidate(_Frozen):
    target: Ref
    score: float = Field(ge=0.0, le=1.0)


class SourcePrediction(_Frozen):
    source: Ref
    candidates: tuple[Candidate, ...] = ()
    chosen: tuple[Ref, ...] = ()
    confidence: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _check(self) -> Self:
        scores = [c.score for c in self.candidates]
        if any(a < b for a, b in pairwise(scores)):
            raise ValueError(f"{self.source}: candidates must be ranked best first")
        targets = [c.target for c in self.candidates]
        if len(set(targets)) != len(targets):
            raise ValueError(f"{self.source}: candidates repeat a target")
        if len(set(self.chosen)) != len(self.chosen):
            raise ValueError(f"{self.source}: chosen repeats a target")
        missing = [str(t) for t in self.chosen if t not in set(targets)]
        if missing:
            raise ValueError(f"{self.source}: chosen {missing} not among the candidates")
        return self

    @property
    def is_no_match(self) -> bool:
        return not self.chosen


class ProposedMapping(_Frozen):
    """How a mapper proposes to fill one target column."""

    target: Ref
    sources: tuple[Ref, ...] = Field(min_length=1)
    transforms: tuple[Transform, ...] = ()
    confidence: float = Field(ge=0.0, le=1.0)


ParamValue = float | int | str | bool


class PredictionSet(_Frozen):
    pair: Identifier
    split: DatasetSplit
    system: str
    version: str
    params: dict[str, ParamValue]
    predictions: tuple[SourcePrediction, ...]
    mappings: tuple[ProposedMapping, ...] = ()

    @model_validator(mode="after")
    def _check(self) -> Self:
        sources = [p.source for p in self.predictions]
        repeated = sorted({str(s) for s in sources if sources.count(s) > 1})
        if repeated:
            raise ValueError(f"sources predicted more than once: {repeated}")
        targets = [m.target for m in self.mappings]
        repeated = sorted({str(t) for t in targets if targets.count(t) > 1})
        if repeated:
            raise ValueError(f"targets proposed more than once: {repeated}")
        chosen = {p.source: set(p.chosen) for p in self.predictions}
        for mapping in self.mappings:
            for source in mapping.sources:
                if mapping.target not in chosen.get(source, set()):
                    raise ValueError(f"{mapping.target} proposed from {source}, link not chosen")
        return self

    def by_source(self) -> dict[ColumnRef, SourcePrediction]:
        return {p.source: p for p in self.predictions}
