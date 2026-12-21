"""Closed vocabulary of column transformations.

Values are the text of a CSV cell; ``None`` is SQL NULL. The same vocabulary is
used by the gold standard, by the mapping specification the LLM produces from
Phase 3 on, and by the ETL generator. There is no free-form step: anything not
listed here cannot be expressed, by design.

The ETL generator turns each step into SQL that must accept and return exactly
the same values, so the accepted spellings are defined here by patterns that
Python and PostgreSQL read alike, not by what ``Decimal`` or ``strptime`` allow.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from structa_core.schema import ColumnType

Value = str | None

TRUE_WORDS = ("true", "t", "1")
FALSE_WORDS = ("false", "f", "0")

WHITESPACE = " \t\n\r\f\v"
NUMBER_PATTERN = r"^[+-]?([0-9]{1,40}(\.[0-9]{0,40})?|\.[0-9]{1,40})([eE][+-]?[0-9]{1,2})?$"
DATE_PATTERN = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
TIMESTAMP_PATTERN = (
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}"
    r"([T ]([01][0-9]|2[0-3]):[0-5][0-9](:[0-5][0-9](\.[0-9]{1,6})?)?)?$"
)
INTEGER_MIN, INTEGER_MAX = -(2**63), 2**63 - 1

# Enough digits for any number the pattern accepts times any allowed factor.
_PRECISION = 400


class TransformError(ValueError):
    """A value cannot be transformed as declared."""


def _matches(pattern: str, value: str) -> bool:
    # fullmatch, because "$" alone also matches before a final newline.
    return re.fullmatch(pattern, value) is not None


def _decimal(value: str) -> Decimal:
    text = value.strip(WHITESPACE)
    if not _matches(NUMBER_PATTERN, text):
        raise TransformError(f"not a number: {value!r}")
    return Decimal(text)


def _decimal_text(number: Decimal) -> str:
    with localcontext(prec=_PRECISION):
        text = f"{number.normalize():f}"
    return "0" if text in {"-0", "0"} else text


def _datetime(value: str, text: str, what: str) -> datetime:
    try:
        return datetime.fromisoformat(text)
    except ValueError as exc:
        raise TransformError(f"not {what}: {value!r}") from exc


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
            if not INTEGER_MIN <= number <= INTEGER_MAX:
                raise TransformError(f"integer out of range: {value!r}")
            return str(int(number))
        case ColumnType.DECIMAL:
            return _decimal_text(_decimal(value))
        case ColumnType.BOOLEAN:
            lowered = value.strip(WHITESPACE).lower()
            if lowered in TRUE_WORDS:
                return "true"
            if lowered in FALSE_WORDS:
                return "false"
            raise TransformError(f"not a boolean: {value!r}")
        case ColumnType.DATE:
            text = value.strip(WHITESPACE)
            if not _matches(DATE_PATTERN, text):
                raise TransformError(f"not an ISO date: {value!r}")
            return _datetime(value, text, "an ISO date").date().isoformat()
        case ColumnType.TIMESTAMP:
            text = value.strip(WHITESPACE)
            if not _matches(TIMESTAMP_PATTERN, text):
                raise TransformError(f"not an ISO timestamp: {value!r}")
            return _datetime(value, text, "an ISO timestamp").isoformat(timespec="seconds")


# Date directives of the closed vocabulary, with their number of digits.
_DIRECTIVES = {"Y": 4, "m": 2, "d": 2, "H": 2, "M": 2, "S": 2}


def date_pattern(fmt: str) -> tuple[str, str]:
    """Regular expression for a date format, and its directives in group order.

    Month, day and time parts may omit a leading zero only where a separator
    delimits them; in compact formats ("%Y%m%d") every part has fixed width.
    """
    pieces = re.findall(r"%.?|[^%]", fmt, flags=re.DOTALL)
    directives = [t[1:] for t in pieces if t.startswith("%")]
    unknown = sorted({d for d in directives if d not in _DIRECTIVES})
    if unknown:
        raise ValueError(f"unsupported directives in date format {fmt!r}: {unknown}")
    if len(set(directives)) != len(directives):
        raise ValueError(f"repeated directive in date format {fmt!r}")
    if not {"Y", "m", "d"} <= set(directives):
        raise ValueError(f"date format {fmt!r} needs %Y, %m and %d")

    def delimits(index: int) -> bool:
        if not 0 <= index < len(pieces):
            return True
        return not pieces[index].startswith("%") and not pieces[index].isdigit()

    parts = []
    for index, piece in enumerate(pieces):
        if not piece.startswith("%"):
            special = piece.isascii() and not piece.isalnum()
            parts.append(f"\\{piece}" if special else piece)
        elif piece == "%Y":
            parts.append("([0-9]{4})")
        elif delimits(index - 1) and delimits(index + 1):
            parts.append("([0-9]{1,2})")
        else:
            parts.append("([0-9]{2})")
    return "^" + "".join(parts) + "$", "".join(directives)


def _parse_date(value: str, fmt: str) -> datetime:
    pattern, directives = date_pattern(fmt)
    found = re.fullmatch(pattern, value.strip(WHITESPACE))
    if found is None:
        raise TransformError(f"{value!r} does not match {fmt!r}")
    part = dict(zip(directives, map(int, found.groups()), strict=True))
    try:
        return datetime(
            part["Y"], part["m"], part["d"], part.get("H", 0), part.get("M", 0), part.get("S", 0)
        )
    except ValueError as exc:
        raise TransformError(f"{value!r} is not a real date for {fmt!r}") from exc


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
    factor: Decimal = Field(gt=-(10**30), lt=10**30, max_digits=60, decimal_places=30)
    ndigits: int = Field(default=2, ge=0, le=10)


class MapValues(_Step):
    """Translate codes. An unmapped code is an error, never silently passed through."""

    kind: Literal["map_values"] = "map_values"
    mapping: dict[str, str] = Field(min_length=1)


class ParseDate(_Step):
    kind: Literal["parse_date"] = "parse_date"
    format: str
    output: Literal["date", "timestamp"] = "date"

    @field_validator("format")
    @classmethod
    def _supported(cls, value: str) -> str:
        date_pattern(value)
        return value


class Concat(_Step):
    """Join several inputs; NULL parts are skipped."""

    kind: Literal["concat"] = "concat"
    separator: str = " "


class Split(_Step):
    """Take one part of a delimited value. A missing or empty part is NULL."""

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
            with localcontext(prec=_PRECISION):
                quantum = Decimal(1).scaleb(-ndigits)
                scaled = (_decimal(value) * factor).quantize(quantum, rounding=ROUND_HALF_UP)
                return f"{scaled + 0:f}"  # adding zero turns -0.00 into 0.00
        case MapValues(mapping=mapping):
            if value not in mapping:
                raise TransformError(f"no mapping for code {value!r}")
            return mapping[value]
        case ParseDate(format=fmt, output=output):
            parsed = _parse_date(value, fmt)
            if output == "date":
                return parsed.date().isoformat()
            return parsed.isoformat(timespec="seconds")
        case Split(separator=separator, index=index):
            parts = value.split(separator)
            return (parts[index].strip(WHITESPACE) or None) if index < len(parts) else None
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
