"""Memory of approved mappings, and which of them to recall for a new source (ADR 0007).

An entry holds names, types, codes and transforms. It never holds a sample of free text:
a mapping that would carry one is not remembered. Recall compares names and codes with
plain rules, so why an entry was recalled can always be explained.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field

from structa_core.baseline import name_similarity, tokenize
from structa_core.gold import Ref
from structa_core.prediction import ProposedMapping
from structa_core.profile import MAX_CODE_LENGTH, MAX_CODES, profile_column
from structa_core.prompt import Rows
from structa_core.schema import ColumnRef, ColumnType, Identifier, Schema
from structa_core.transforms import Concat, Default, MapValues, Split, Transform

RECALL_PER_COLUMN = 3
RECALL_MINIMUM = 0.5
# When both columns hold codes, how much the shared codes weigh next to the name.
CODES_WEIGHT = 0.3
MAX_TARGET_VALUE_LENGTH = 40
MAX_SEPARATOR_LENGTH = 5


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RememberedColumn(_Frozen):
    table: Identifier
    name: Identifier
    type: ColumnType
    codes: tuple[str, ...] = ()


class MemoryEntry(_Frozen):
    source_system: Identifier
    target_system: Identifier
    sources: tuple[RememberedColumn, ...] = Field(min_length=1)
    target: Ref
    target_type: ColumnType
    transforms: tuple[Transform, ...] = ()
    corrected: bool  # a person changed what the model proposed

    def key(self) -> str:
        """One entry per target column of each migration, so approving again replaces it."""
        identity = [self.source_system, self.target_system, str(self.target)]
        return hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:16]


def _codes(rows: Rows, column: str) -> tuple[str, ...]:
    profile = profile_column([row.get(column) for row in rows], ColumnType.TEXT)
    return profile.samples if profile.categorical else ()


def _carries_text(transforms: Sequence[Transform], has_codes: bool) -> bool:
    for step in transforms:
        if isinstance(step, Default):
            return True
        if isinstance(step, Concat | Split) and len(step.separator) > MAX_SEPARATOR_LENGTH:
            return True
        if isinstance(step, MapValues) and (
            not has_codes
            or len(step.mapping) > MAX_CODES
            or any(len(code) > MAX_CODE_LENGTH for code in step.mapping)
            or any(len(value) > MAX_TARGET_VALUE_LENGTH for value in step.mapping.values())
        ):
            return True
    return False


def remember(
    mapping: ProposedMapping,
    source: Schema,
    source_rows: Mapping[str, Rows],
    target: Schema,
    *,
    corrected: bool,
) -> MemoryEntry | None:
    """The entry for an approved mapping, or None when it would carry free text."""
    columns = tuple(
        RememberedColumn(
            table=ref.table,
            name=ref.column,
            type=source.column(ref).type,
            codes=_codes(source_rows.get(ref.table, []), ref.column),
        )
        for ref in mapping.sources
    )
    if _carries_text(mapping.transforms, has_codes=all(c.codes for c in columns)):
        return None
    return MemoryEntry(
        source_system=source.system,
        target_system=target.system,
        sources=columns,
        target=mapping.target,
        target_type=target.column(mapping.target).type,
        transforms=mapping.transforms,
        corrected=corrected,
    )


def _similarity(column: RememberedColumn, other: RememberedColumn) -> float:
    if column.type is not other.type:
        return 0.0
    name = name_similarity(tokenize(column.name), tokenize(other.name))
    if not column.codes and not other.codes:
        return name
    union = set(column.codes) | set(other.codes)
    shared = len(set(column.codes) & set(other.codes)) / len(union)
    return (1 - CODES_WEIGHT) * name + CODES_WEIGHT * shared


@dataclass(frozen=True)
class Recalled:
    entry: MemoryEntry
    resembles: tuple[ColumnRef, ...]


def recall(
    entries: Sequence[MemoryEntry],
    source: Schema,
    source_rows: Mapping[str, Rows],
    target: Schema,
) -> tuple[Recalled, ...]:
    """The entries most like each source column, among those whose target exists here."""
    known = {ref: target.column(ref).type for ref in target.column_refs()}
    usable = sorted(
        (
            e
            for e in entries
            if e.target_system == target.system and known.get(e.target) is e.target_type
        ),
        key=lambda e: e.key(),
    )
    found: dict[str, tuple[MemoryEntry, list[ColumnRef]]] = {}
    for ref in source.column_refs():
        column = RememberedColumn(
            table=ref.table,
            name=ref.column,
            type=source.column(ref).type,
            codes=_codes(source_rows.get(ref.table, []), ref.column),
        )
        scored = [(max(_similarity(column, s) for s in e.sources), e) for e in usable]
        ranked = sorted(
            ((score, e) for score, e in scored if score >= RECALL_MINIMUM),
            key=lambda item: (-item[0], item[1].key()),
        )
        for _, entry in ranked[:RECALL_PER_COLUMN]:
            found.setdefault(entry.key(), (entry, []))[1].append(ref)
    return tuple(
        Recalled(entry=entry, resembles=tuple(refs))
        for entry, refs in sorted(found.values(), key=lambda item: str(item[0].target))
    )
