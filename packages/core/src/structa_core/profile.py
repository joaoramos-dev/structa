"""Column profiles with masked samples: what a model may see of the data (ADR 0005).

Raw values never leave this module unmasked, except short codes of low-cardinality
columns (Y/N, R/W/V), which carry no personal data and which a mapping needs to see.
"""

from __future__ import annotations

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


class ColumnProfile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    type: ColumnType
    null_rate: float
    distinct: int
    categorical: bool
    pattern: str | None
    samples: tuple[str, ...]


def profile_column(values: Sequence[Value], type_: ColumnType) -> ColumnProfile:
    present = [v for v in values if v is not None]
    null_rate = round(1 - len(present) / len(values), 4) if values else 0.0
    distinct = sorted(set(present))
    categorical = (
        0 < len(distinct) <= MAX_CODES
        and all(len(v) <= MAX_CODE_LENGTH for v in distinct)
        and len(present) >= MIN_REPEATS * len(distinct)
    )
    shapes = Counter(mask_value(v) for v in present)
    pattern = min(shapes, key=lambda s: (-shapes[s], s)) if shapes else None
    samples = distinct if categorical else sorted(shapes)
    return ColumnProfile(
        type=type_,
        null_rate=null_rate,
        distinct=len(distinct),
        categorical=categorical,
        pattern=pattern,
        samples=tuple(samples[:MAX_SAMPLES]),
    )


def profile_table(table: Table, rows: Sequence[Mapping[str, Value]]) -> dict[str, ColumnProfile]:
    return {
        column.name: profile_column([row.get(column.name) for row in rows], column.type)
        for column in table.columns
    }
