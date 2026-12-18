"""Closed vocabulary of column transformations.

Values are the text of a CSV cell; ``None`` is SQL NULL. The same vocabulary is
used by the gold standard, by the mapping specification the LLM produces from
Phase 3 on, and by the ETL generator. There is no free-form step: anything not
listed here cannot be expressed, by design.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from structa_core.schema import ColumnType

Value = str | None

_TRUE = {"true", "t", "1"}
_FALSE = {"false", "f", "0"}


class TransformError(ValueError):
    """A value cannot be transformed as declared."""


def _decimal(value: str) -> Decimal:
    try:
        number = Decimal(value.strip())
    except InvalidOperation as exc:
        raise TransformError(f"not a number: {value!r}") from exc
    if not number.is_finite():
        raise TransformError(f"not a finite number: {value!r}")
    return number


def _decimal_text(number: Decimal) -> str:
    text = f"{number.normalize():f}"
    return "0" if text in {"-0", "0"} else text


def normalize(value: Value, type_: ColumnType) -> Value:
    """Canonical text of ``value`` for ``type_``, used to compare values."""
    if value is None:
        return None
    match type_:
        case ColumnType.TEXT:
            return value
        case ColumnType.INTEGER:
            number = _decimal(value)
            if number != number.to_integral_value():
                raise TransformError(f"not an integer: {value!r}")
            return str(int(number))
        case ColumnType.DECIMAL:
            return _decimal_text(_decimal(value))
        case ColumnType.BOOLEAN:
            lowered = value.strip().lower()
            if lowered in _TRUE:
                return "true"
            if lowered in _FALSE:
                return "false"
            raise TransformError(f"not a boolean: {value!r}")
        case ColumnType.DATE:
            try:
                return date.fromisoformat(value.strip()).isoformat()
            except ValueError as exc:
                raise TransformError(f"not an ISO date: {value!r}") from exc
        case ColumnType.TIMESTAMP:
            try:
                return datetime.fromisoformat(value.strip()).isoformat(timespec="seconds")
            except ValueError as exc:
                raise TransformError(f"not an ISO timestamp: {value!r}") from exc


class _Step(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Identity(_Step):
    kind: Literal["identity"] = "identity"


class Cast(_Step):
    kind: Literal["cast"] = "cast"
    to: ColumnType


class Scale(_Step):
    """Multiply by a constant (units, cents), rounding half up."""

    kind: Literal["scale"] = "scale"
    factor: Decimal
    ndigits: int = Field(default=2, ge=0, le=10)


class MapValues(_Step):
    """Translate codes. An unmapped code is an error, never silently passed through."""

    kind: Literal["map_values"] = "map_values"
    mapping: dict[str, str]


class ParseDate(_Step):
    kind: Literal["parse_date"] = "parse_date"
    format: str
    output: Literal["date", "timestamp"] = "date"


class Concat(_Step):
    """Join several inputs; NULL parts are skipped."""

    kind: Literal["concat"] = "concat"
    separator: str = " "


class Split(_Step):
    """Take one part of a delimited value."""

    kind: Literal["split"] = "split"
    separator: str = Field(min_length=1)
    index: int = Field(ge=0)


class Default(_Step):
    """Constant for a target column that has no source."""

    kind: Literal["default"] = "default"
    value: Value


Transform = Annotated[
    Identity | Cast | Scale | MapValues | ParseDate | Concat | Split | Default,
    Field(discriminator="kind"),
]


def _apply_one(step: Transform, value: Value) -> Value:
    if value is None:
        return None
    match step:
        case Identity():
            return value
        case Cast(to=to):
            return normalize(value, to)
        case Scale(factor=factor, ndigits=ndigits):
            quantum = Decimal(1).scaleb(-ndigits)
            scaled = (_decimal(value) * factor).quantize(quantum, rounding=ROUND_HALF_UP)
            return f"{scaled:f}"
        case MapValues(mapping=mapping):
            if value not in mapping:
                raise TransformError(f"no mapping for code {value!r}")
            return mapping[value]
        case ParseDate(format=fmt, output=output):
            try:
                parsed = datetime.strptime(value.strip(), fmt)
            except ValueError as exc:
                raise TransformError(f"{value!r} does not match {fmt!r}") from exc
            if output == "date":
                return parsed.date().isoformat()
            return parsed.isoformat(timespec="seconds")
        case Split(separator=separator, index=index):
            parts = value.split(separator)
            return parts[index].strip() if index < len(parts) else None
        case Concat() | Default():
            raise TransformError(f"{step.kind} must be the first step")


def apply_pipeline(steps: Sequence[Transform], inputs: Sequence[Value]) -> Value:
    """Apply ``steps`` in order to the source values of one row."""
    remaining = list(steps)
    first = remaining[0] if remaining else None

    if isinstance(first, Default):
        if inputs:
            raise TransformError("default takes no input")
        value = first.value
        remaining = remaining[1:]
    elif isinstance(first, Concat):
        parts = [v for v in inputs if v is not None]
        value = first.separator.join(parts) if parts else None
        remaining = remaining[1:]
    elif len(inputs) > 1:
        raise TransformError("several inputs need concat as the first step")
    elif len(inputs) == 1:
        value = inputs[0]
    else:
        raise TransformError("this pipeline needs exactly one input")

    for step in remaining:
        value = _apply_one(step, value)
    return value
