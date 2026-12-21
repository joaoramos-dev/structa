"""From proposed mappings to a migration that can run (ADR 0006).

A mapper proposes columns one by one; a migration needs whole tables. Whatever cannot be
part of a valid specification is left out and reported, never repaired: the result either
passes ``validate_spec`` or is None.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from structa_core.migration import ColumnRule, MigrationSpec, TableRule, validate_spec
from structa_core.prediction import PredictionSet, ProposedMapping
from structa_core.schema import ColumnRef, Schema
from structa_core.transforms import Default


@dataclass(frozen=True)
class Assembly:
    spec: MigrationSpec | None
    left_out: tuple[str, ...]


def proposed_mappings(predictions: PredictionSet) -> tuple[ProposedMapping, ...]:
    """The proposals of a mapper. One that only links columns proposes plain copies."""
    if predictions.mappings:
        return predictions.mappings
    best: dict[ColumnRef, ProposedMapping] = {}
    for item in predictions.predictions:
        for target in item.chosen:
            current = best.get(target)
            if current is None or item.confidence > current.confidence:
                best[target] = ProposedMapping(
                    target=target, sources=(item.source,), confidence=item.confidence
                )
    return tuple(best.values())


def _source_table(mappings: Sequence[ProposedMapping]) -> str:
    """The source table with most proposals; then the most confident; then by name."""
    votes: dict[str, list[float]] = defaultdict(list)
    for mapping in mappings:
        votes[mapping.sources[0].table].append(mapping.confidence)
    return min(votes, key=lambda name: (-len(votes[name]), -sum(votes[name]), name))


def assemble(
    mappings: Sequence[ProposedMapping],
    defaults: Mapping[ColumnRef, Default],
    source: Schema,
    target: Schema,
) -> Assembly:
    """Build the specification. ``defaults`` are constants a person sets, never a mapper."""
    left_out: list[str] = []
    by_table: dict[str, list[ProposedMapping]] = defaultdict(list)
    for mapping in mappings:
        if len({s.table for s in mapping.sources}) > 1:
            left_out.append(f"{mapping.target}: joins columns of different tables")
        elif mapping.target in defaults:
            left_out.append(f"{mapping.target}: a person already set a constant for it")
        else:
            by_table[mapping.target.table].append(mapping)

    rules: dict[str, dict[str, ColumnRule]] = {}
    origin: dict[str, str] = {}
    for table, proposals in by_table.items():
        origin[table] = _source_table(proposals)
        rules[table] = {
            ref.column: ColumnRule(target=ref.column, transforms=(default,))
            for ref, default in defaults.items()
            if ref.table == table
        }
        for mapping in proposals:
            found = mapping.sources[0].table
            if found != origin[table]:
                left_out.append(f"{mapping.target}: comes from {found}, not {origin[table]}")
                continue
            rules[table][mapping.target.column] = ColumnRule(
                target=mapping.target.column,
                sources=tuple(s.column for s in mapping.sources),
                transforms=mapping.transforms,
            )

    # Leaving out a table can orphan another one, so repeat until nothing changes.
    changed = True
    while changed:
        changed = False
        for table in list(rules):
            schema = target.table(table)
            for fk in schema.foreign_keys:
                if fk.column in rules[table] and fk.ref_table not in rules:
                    del rules[table][fk.column]
                    left_out.append(f"{table}.{fk.column}: {fk.ref_table} is not migrated")
                    changed = True
            missing = [
                c.name
                for c in schema.columns
                if (not c.nullable or c.name in schema.primary_key) and c.name not in rules[table]
            ]
            if missing:
                del rules[table]
                left_out.append(f"{table}: table left out, nothing fills {', '.join(missing)}")
                changed = True

    if not rules:
        return Assembly(None, tuple(left_out))
    spec = MigrationSpec(
        source_system=source.system,
        target_system=target.system,
        tables=tuple(
            TableRule(
                target=t.name,
                source=origin[t.name],
                columns=tuple(rules[t.name][c.name] for c in t.columns if c.name in rules[t.name]),
            )
            for t in target.tables
            if t.name in rules
        ),
    )
    problems = validate_spec(spec, source, target)
    if problems:
        return Assembly(None, (*left_out, *problems))
    return Assembly(spec, tuple(left_out))
