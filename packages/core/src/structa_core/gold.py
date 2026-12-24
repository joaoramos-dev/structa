"""Gold standard: the annotated correct mapping between two schemas."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping as MappingABC
from enum import StrEnum
from typing import Annotated, Any, Self

import yaml
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    model_validator,
)

from structa_core.schema import ColumnRef, Identifier, Schema
from structa_core.text import load_yaml
from structa_core.transforms import Concat, Default, Identity, Transform


def _parse_ref(value: Any) -> Any:
    return ColumnRef.parse(value) if isinstance(value, str) else value


Ref = Annotated[ColumnRef, BeforeValidator(_parse_ref), PlainSerializer(str, return_type=str)]


class Difficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


_RANK = {Difficulty.EASY: 0, Difficulty.MEDIUM: 1, Difficulty.HARD: 2}


class Category(StrEnum):
    DIRECT = "direct"
    TRANSFORM = "transform"
    MERGE = "merge"
    SPLIT = "split"
    NO_MATCH = "no_match"


class DatasetSplit(StrEnum):
    DEV = "dev"
    TEST = "test"
    AGENT = "agent"  # correction memory and review loop, measured apart (ADR 0007)


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ColumnMapping(_Frozen):
    target: Ref
    sources: tuple[Ref, ...] = Field(min_length=1)
    transforms: tuple[Transform, ...] = ()
    difficulty: Difficulty
    tags: tuple[str, ...] = ()
    note: str | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if len({s.table for s in self.sources}) > 1:
            raise ValueError(f"{self.target}: sources must come from one table")
        if len(self.sources) > 1 and not (
            self.transforms and isinstance(self.transforms[0], Concat)
        ):
            raise ValueError(f"{self.target}: several sources need concat as the first step")
        if any(isinstance(t, Default) for t in self.transforms):
            raise ValueError(f"{self.target}: default belongs in target_defaults")
        return self

    @property
    def is_identity(self) -> bool:
        return all(isinstance(t, Identity) for t in self.transforms)


class NoMatch(_Frozen):
    source: Ref
    difficulty: Difficulty
    tags: tuple[str, ...] = ()
    note: str | None = None


class TargetDefault(_Frozen):
    target: Ref
    transforms: tuple[Transform, ...] = Field(min_length=1)
    note: str | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if not isinstance(self.transforms[0], Default):
            raise ValueError(f"{self.target}: target_defaults must start with a default step")
        return self


class GoldStandard(_Frozen):
    pair: Identifier
    split: DatasetSplit
    source_system: Identifier
    target_system: Identifier
    mappings: tuple[ColumnMapping, ...]
    no_match: tuple[NoMatch, ...] = ()
    target_defaults: tuple[TargetDefault, ...] = ()

    @model_validator(mode="after")
    def _check(self) -> Self:
        targets = [m.target for m in self.mappings] + [d.target for d in self.target_defaults]
        repeated = sorted({str(t) for t in targets if targets.count(t) > 1})
        if repeated:
            raise ValueError(f"target columns filled more than once: {repeated}")
        unmatched = [n.source for n in self.no_match]
        repeated = sorted({str(s) for s in unmatched if unmatched.count(s) > 1})
        if repeated:
            raise ValueError(f"no_match lists columns more than once: {repeated}")
        mapped = {s for m in self.mappings for s in m.sources}
        both = sorted(str(s) for s in mapped & set(unmatched))
        if both:
            raise ValueError(f"columns both mapped and no_match: {both}")
        return self

    def targets_by_source(self) -> dict[ColumnRef, frozenset[ColumnRef]]:
        found: dict[ColumnRef, set[ColumnRef]] = defaultdict(set)
        for mapping in self.mappings:
            for source in mapping.sources:
                found[source].add(mapping.target)
        result = {s: frozenset(t) for s, t in found.items()}
        result.update({n.source: frozenset() for n in self.no_match})
        return result

    def source_categories(self) -> dict[ColumnRef, Category]:
        uses: dict[ColumnRef, list[ColumnMapping]] = defaultdict(list)
        for mapping in self.mappings:
            for source in mapping.sources:
                uses[source].append(mapping)
        categories: dict[ColumnRef, Category] = {}
        for source, mappings in uses.items():
            if len(mappings) > 1:
                categories[source] = Category.SPLIT
            elif len(mappings[0].sources) > 1:
                categories[source] = Category.MERGE
            elif mappings[0].is_identity:
                categories[source] = Category.DIRECT
            else:
                categories[source] = Category.TRANSFORM
        categories.update({n.source: Category.NO_MATCH for n in self.no_match})
        return categories

    def source_difficulty(self) -> dict[ColumnRef, Difficulty]:
        result: dict[ColumnRef, Difficulty] = {}
        for mapping in self.mappings:
            for source in mapping.sources:
                current = result.get(source)
                if current is None or _RANK[mapping.difficulty] > _RANK[current]:
                    result[source] = mapping.difficulty
        result.update({n.source: n.difficulty for n in self.no_match})
        return result

    def source_tags(self) -> dict[ColumnRef, frozenset[str]]:
        found: dict[ColumnRef, set[str]] = defaultdict(set)
        for mapping in self.mappings:
            for source in mapping.sources:
                found[source].update(mapping.tags)
        for item in self.no_match:
            found[item.source].update(item.tags)
        return {s: frozenset(t) for s, t in found.items()}

    def to_yaml(self) -> str:
        data = _prune(self.model_dump(mode="json"))
        return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)


def _prune(value: Any) -> Any:
    """Drop None and empty lists from dicts, keeping every transform's kind."""
    if isinstance(value, dict):
        return {k: _prune(v) for k, v in value.items() if v is not None and v != []}
    if isinstance(value, list):
        return [_prune(v) for v in value]
    return value


def load_gold(text: str) -> GoldStandard:
    return GoldStandard.model_validate(load_yaml(text))


def validate_against(gold: GoldStandard, source: Schema, target: Schema) -> list[str]:
    """Problems that need both schemas to detect. Empty list means valid."""
    errors: list[str] = []
    if gold.source_system != source.system:
        errors.append(f"source system is {source.system}, gold says {gold.source_system}")
    if gold.target_system != target.system:
        errors.append(f"target system is {target.system}, gold says {gold.target_system}")

    source_refs = list(source.column_refs())
    target_refs = list(target.column_refs())
    known_sources, known_targets = set(source_refs), set(target_refs)

    annotated = set(gold.targets_by_source())
    for ref in sorted(annotated - known_sources, key=str):
        errors.append(f"unknown source column: {ref}")
    filled = {m.target for m in gold.mappings} | {d.target for d in gold.target_defaults}
    for ref in sorted(filled - known_targets, key=str):
        errors.append(f"unknown target column: {ref}")

    for ref in source_refs:
        if ref not in annotated:
            errors.append(f"source column not annotated: {ref}")
    for ref in target_refs:
        if ref not in filled and not target.column(ref).nullable:
            errors.append(f"required target column not filled: {ref}")
    return errors


def check_minimums(
    gold: GoldStandard,
    categories: MappingABC[Category, int],
    tags: MappingABC[str, int],
) -> list[str]:
    """Shortfalls against minimum counts of source columns per category and tag."""
    errors: list[str] = []
    category_of = gold.source_categories()
    for category, minimum in categories.items():
        count = sum(1 for c in category_of.values() if c is category)
        if count < minimum:
            errors.append(
                f"category {category.value}: {count} source columns, need at least {minimum}"
            )
    tags_of = gold.source_tags()
    for tag, minimum in tags.items():
        count = sum(1 for t in tags_of.values() if tag in t)
        if count < minimum:
            errors.append(f"tag {tag}: {count} source columns, need at least {minimum}")
    return errors
