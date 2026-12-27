"""What looks wrong in a mapping, besides rows the database rejects (ADR 0007).

Deterministic checks on the source rows and on what the target already holds. An alert
names a target column and a reason; it shows codes, never free text. Two codes with their
meanings exchanged raise no alert: every value is valid, and only a person can tell.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from structa_core.gold import Ref
from structa_core.prediction import ProposedMapping
from structa_core.profile import MAX_CODES, few_values, is_code
from structa_core.prompt import Rows
from structa_core.schema import ColumnRef, ColumnType, Schema
from structa_core.transforms import (
    MapValues,
    TransformError,
    Value,
    apply_pipeline,
    normalize,
)


class AlertCode(StrEnum):
    UNTRANSLATED_CODE = "untranslated_code"
    INVALID_VALUE = "invalid_value"
    OUTSIDE_TARGET_CODES = "outside_target_codes"
    EMPTY_COLUMN = "empty_column"
    NOT_FILLED = "not_filled"
    REJECTED = "rejected"  # found by the simulation


class Alert(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    target: Ref
    code: AlertCode
    count: int
    values: tuple[str, ...] = ()
    detail: str = ""


def _shown(values: Collection[str], *, are_codes: bool) -> tuple[str, ...]:
    """Codes a reviewer needs to see. Anything that may be free text stays out."""
    if are_codes and len(values) <= MAX_CODES and all(is_code(v) for v in values):
        return tuple(sorted(values))
    return ()


def _untranslated(mapping: ProposedMapping, inputs: Sequence[Value]) -> str | None:
    """The code no map_values step lists, if that is why the row fails."""
    for index, step in enumerate(mapping.transforms):
        if isinstance(step, MapValues):
            try:
                before = apply_pipeline(mapping.transforms[:index], inputs)
            except TransformError:
                return None
            if before is not None and before not in step.mapping:
                return before
    return None


def _check_mapping(
    mapping: ProposedMapping,
    rows: Rows,
    target_type: ColumnType,
    in_use: Sequence[Value],
    *,
    hidden: bool,
) -> list[Alert]:
    produced: Counter[str] = Counter()
    untranslated: Counter[str] = Counter()
    invalid = 0
    for row in rows:
        inputs = [row.get(s.column) for s in mapping.sources]
        try:
            value = normalize(apply_pipeline(mapping.transforms, inputs), target_type)
        except TransformError:
            code = _untranslated(mapping, inputs)
            if code is None:
                invalid += 1
            else:
                untranslated[code] += 1
            continue
        if value is not None:
            produced[value] += 1

    source_values = [row.get(mapping.sources[0].column) for row in rows]
    source_codes = not hidden and bool(few_values(source_values))
    alerts = []
    if untranslated:
        alerts.append(
            Alert(
                target=mapping.target,
                code=AlertCode.UNTRANSLATED_CODE,
                count=untranslated.total(),
                values=_shown(untranslated, are_codes=source_codes),
            )
        )
    if invalid:
        alerts.append(Alert(target=mapping.target, code=AlertCode.INVALID_VALUE, count=invalid))
    known = few_values(in_use)
    if target_type is ColumnType.TEXT and known:
        outside = {v: n for v, n in produced.items() if v not in known}
        if outside:
            alerts.append(
                Alert(
                    target=mapping.target,
                    code=AlertCode.OUTSIDE_TARGET_CODES,
                    count=sum(outside.values()),
                    values=_shown(outside, are_codes=source_codes),
                )
            )
    # A column empty in the target too is not a problem of the mapping.
    if rows and not produced and not alerts and any(v is not None for v in in_use):
        alerts.append(Alert(target=mapping.target, code=AlertCode.EMPTY_COLUMN, count=len(rows)))
    return alerts


def check_mappings(
    mappings: Sequence[ProposedMapping],
    filled: Collection[ColumnRef],
    source: Schema,
    source_rows: Mapping[str, Rows],
    target: Schema,
    target_rows: Mapping[str, Rows],
) -> tuple[Alert, ...]:
    """Alerts in target schema order. ``filled`` are the columns the migration will load."""
    by_target = {m.target: m for m in mappings}
    alerts: list[Alert] = []
    for ref in target.column_refs():
        in_use = [row.get(ref.column) for row in target_rows.get(ref.table, [])]
        mapping = by_target.get(ref)
        if mapping is not None:
            rows = source_rows.get(mapping.sources[0].table, [])
            hidden = target.column(ref).sensitive or any(
                source.column(s).sensitive for s in mapping.sources
            )
            alerts += _check_mapping(mapping, rows, target.column(ref).type, in_use, hidden=hidden)
        if ref not in filled and (not in_use or any(v is not None for v in in_use)):
            alerts.append(Alert(target=ref, code=AlertCode.NOT_FILLED, count=0))
    return tuple(alerts)
