"""Check that a gold standard actually reproduces the target data.

Tables that hold the same collection of entities have the same rows in the same
order (see ADR 0003), so each mapping can be checked row by row: applying its
transforms to the source cells must give the target cell.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from structa_core.gold import GoldStandard
from structa_core.schema import ColumnRef, ColumnType, Schema
from structa_core.transforms import Transform, TransformError, Value, apply_pipeline, normalize

Row = Mapping[str, Value]
Tables = Mapping[str, Sequence[Row]]


def parse_csv(text: str) -> list[dict[str, Value]]:
    """Read CSV text with a header row. Empty cells become None (NULL)."""
    reader = csv.DictReader(io.StringIO(text, newline=""))
    return [{k: (v if v != "" else None) for k, v in row.items()} for row in reader]


def to_csv(columns: Sequence[str], rows: Sequence[Row]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow(["" if row[c] is None else row[c] for c in columns])
    return buffer.getvalue()


@dataclass
class ConsistencyReport:
    cells_checked: int = 0
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def _compare_column(
    report: ConsistencyReport,
    target: ColumnRef,
    target_type: ColumnType,
    pairs: Sequence[tuple[Sequence[Value], Value]],
    transforms: Sequence[Transform],
    cap: int,
) -> None:
    shown = hidden = 0
    for index, (inputs, found) in enumerate(pairs):
        report.cells_checked += 1
        try:
            expected = normalize(apply_pipeline(transforms, inputs), target_type)
            actual = normalize(found, target_type)
        except TransformError as exc:
            message = f"{target} row {index}: {exc}"
        else:
            if expected == actual:
                continue
            message = f"{target} row {index}: expected {expected!r}, found {actual!r}"
        if shown < cap:
            report.problems.append(message)
            shown += 1
        else:
            hidden += 1
    if hidden:
        report.problems.append(f"{target}: {hidden} more mismatches not shown")


def check_consistency(
    gold: GoldStandard,
    target_schema: Schema,
    source_rows: Tables,
    target_rows: Tables,
    max_problems_per_column: int = 5,
) -> ConsistencyReport:
    report = ConsistencyReport()

    for mapping in gold.mappings:
        source_table = mapping.sources[0].table
        target = mapping.target
        if source_table not in source_rows:
            report.problems.append(f"{target}: no data for source table {source_table}")
            continue
        if target.table not in target_rows:
            report.problems.append(f"{target}: no data for target table {target.table}")
            continue
        sources, targets = source_rows[source_table], target_rows[target.table]
        if len(sources) != len(targets):
            report.problems.append(
                f"{target}: {source_table} has {len(sources)} rows, "
                f"{target.table} has {len(targets)}"
            )
            continue
        pairs: list[tuple[Sequence[Value], Value]] = [
            ([s[ref.column] for ref in mapping.sources], t[target.column])
            for s, t in zip(sources, targets, strict=True)
        ]
        _compare_column(
            report,
            target,
            target_schema.column(target).type,
            pairs,
            mapping.transforms,
            max_problems_per_column,
        )

    for default in gold.target_defaults:
        target = default.target
        if target.table not in target_rows:
            report.problems.append(f"{target}: no data for target table {target.table}")
            continue
        default_pairs: list[tuple[Sequence[Value], Value]] = [
            ((), row[target.column]) for row in target_rows[target.table]
        ]
        _compare_column(
            report,
            target,
            target_schema.column(target).type,
            default_pairs,
            default.transforms,
            max_problems_per_column,
        )

    return report
