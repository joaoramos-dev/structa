"""Column profiles with masked samples: what a model may see of the data (ADR 0006).

Raw values never leave this module unmasked, except short codes of low-cardinality
columns (Y/N, R/W/V), which carry no personal data and which a mapping needs to see.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping, Sequence

from pydantic import BaseModel, ConfigDict

from structa_core.schema import ColumnType, Table
from structa_core.transforms import Value

MAX_SAMPLES = 5
# A column is a set of codes when it has few distinct short values that repeat.
MAX_CODES = 10
MAX_CODE_LENGTH = 12
MIN_REPEATS = 2
# More shapes than this is free text; fewer is a format, such as a date or a document number.
MAX_FORMATS = 2
COARSE_SAMPLES = 3
_DATE = re.compile(r"(\d{1,2})[/.-](\d{1,2})[/.-]\d{4}\b")


def mask_value(value: str) -> str:
    """Keep only the shape: letters become x or X, digits become 9, the rest stays."""
    out = []
    for char in value:
        if char.isdigit():
            out.append("9")
        elif char.isalpha():
            out.append("X" if char.isupper() else "x")
        else:
            out.append(char)
    return "".join(out)


def _date_parts_max(values: Sequence[str]) -> tuple[int, int] | None:
    """The largest first and second numbers of dates like 18/03/2022: above 12 is the day."""
    found = [_DATE.match(v) for v in values]
    parts = [(int(m[1]), int(m[2])) for m in found if m]
    if not parts or len(parts) != len(values):
        return None
    return max(first for first, _ in parts), max(second for _, second in parts)


class ColumnProfile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    type: ColumnType
    null_rate: float
    distinct: int
    categorical: bool
    pattern: str | None
    samples: tuple[str, ...]
    date_parts_max: tuple[int, int] | None = None


def profile_column(
    values: Sequence[Value], type_: ColumnType, *, coarse: bool = False
) -> ColumnProfile:
    """Describe a column. ``coarse`` shows free text only as general shapes (Xx Xx, 9).

    The exact shapes of free text work as a fingerprint of the rows; the general ones do not.
    """
    present = [v for v in values if v is not None]
    null_rate = round(1 - len(present) / len(values), 4) if values else 0.0
    distinct = sorted(set(present))
    categorical = (
        0 < len(distinct) <= MAX_CODES
        and all(len(v) <= MAX_CODE_LENGTH for v in distinct)
        and len(present) >= MIN_REPEATS * len(distinct)
    )
    shapes = Counter(mask_value(v) for v in present)
    if coarse and len(shapes) > MAX_FORMATS:
        shapes = Counter(re.sub(r"([xX9])\1+", r"\1", mask_value(v)) for v in present)
    pattern = min(shapes, key=lambda s: (-shapes[s], s)) if shapes else None
    if categorical:
        samples = distinct
    elif coarse:
        samples = sorted(sorted(shapes, key=lambda s: (-shapes[s], s))[:COARSE_SAMPLES])
    else:
        samples = sorted(shapes)[:MAX_SAMPLES]
    return ColumnProfile(
        type=type_,
        null_rate=null_rate,
        distinct=len(distinct),
        categorical=categorical,
        pattern=pattern,
        samples=tuple(samples),
        date_parts_max=None if categorical else _date_parts_max(present),
    )


def profile_table(table: Table, rows: Sequence[Mapping[str, Value]]) -> dict[str, ColumnProfile]:
    return {
        column.name: profile_column([row.get(column.name) for row in rows], column.type)
        for column in table.columns
    }
