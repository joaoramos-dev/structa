"""Candidate search: which target columns the model may choose from (ADR 0006).

For each source table: every column of the target tables that best match it, plus the
best baseline candidates of each of its columns from any other table. The model can
only pick from this set, so its size trades recall (coverage) against prompt cost.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from structa_core.baseline import BaselineParams, ScoredPairs
from structa_core.schema import ColumnRef


@dataclass(frozen=True)
class CandidateParams:
    tables: int = 2
    columns: int = 8

    def __post_init__(self) -> None:
        if self.tables < 0 or self.columns < 0:
            raise ValueError("tables and columns cannot be negative")
        if self.tables == 0 and self.columns == 0:
            raise ValueError("offer at least one table or one column")


def candidate_targets(
    pairs: ScoredPairs, params: BaselineParams, offer: CandidateParams
) -> dict[str, tuple[ColumnRef, ...]]:
    """Target columns offered for each source table, in target schema order."""
    order: dict[ColumnRef, int] = {}
    by_source_table: dict[str, list[ColumnRef]] = defaultdict(list)
    for source, row in pairs.items():
        by_source_table[source.table].append(source)
        for ref, _ in row:
            order.setdefault(ref, len(order))

    result: dict[str, tuple[ColumnRef, ...]] = {}
    for table, sources in by_source_table.items():
        table_score: dict[str, float] = defaultdict(float)
        chosen: set[ColumnRef] = set()
        for source in sources:
            scored = sorted(
                ((params.score(f), ref) for ref, f in pairs[source]),
                key=lambda s: (-s[0], order[s[1]]),
            )
            best_in_table: dict[str, float] = {}
            for score, ref in scored:
                best_in_table.setdefault(ref.table, score)
            for name, score in best_in_table.items():
                table_score[name] += score
            chosen.update(ref for _, ref in scored[: offer.columns])
        tables = sorted(table_score, key=lambda name: (-table_score[name], name))
        top = set(tables[: offer.tables])
        chosen.update(ref for ref in order if ref.table in top)
        result[table] = tuple(sorted(chosen, key=order.__getitem__))
    return result
