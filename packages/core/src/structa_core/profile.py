"""Column profiles with masked samples: what a model may see of the data (ADRs 0006, 0009).

Raw values never leave this module unmasked, except the codes of low-cardinality columns
(Y/N, R/W/V), which a mapping needs to see. No rule can tell a code from a short name
written in one word: ``sensitive`` in the schema is how a person says what must be hidden.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Mapping, Sequence

from pydantic import BaseModel, ConfigDict

from structa_core.schema import ColumnType, Table
from structa_core.text import visible
from structa_core.transforms import Value

MAX_SAMPLES = 5
# A column is a set of codes when it has few distinct short values that repeat.
MAX_CODES = 10
MAX_CODE_LENGTH = 12
MIN_REPEATS = 2
# Phones, documents and dates have more digits than a code does.
MAX_CODE_DIGITS = 5
_NOT_A_CODE = re.compile(r"\s|@|\d{4}|\d\D\d{1,2}\D\d")
MAX_SHAPE_LENGTH = 200
# More shapes than this is free text; fewer is a format, such as a date or a document number.
MAX_FORMATS = 2
COARSE_SAMPLES = 3
_DATE = re.compile(r"(\d{1,2})[/.-](\d{1,2})[/.-]\d{4}\b")


def mask_value(value: str) -> str:
    """Keep only the shape: letters become x or X, numbers become 9, punctuation stays."""
    out = []
    for char in visible(value):
        kind = unicodedata.category(char)[0]
        if kind == "N":
            out.append("9")
        elif kind in "LM":
            out.append("X" if char.isupper() else "x")
        else:
            out.append(char)
    return "".join(out)


def is_code(value: str) -> bool:
    """Whether a value may be shown as it is."""
    return (
        len(value) <= MAX_CODE_LENGTH
        and value.isprintable()
        and _NOT_A_CODE.search(value) is None
        and sum(c.isdigit() for c in value) <= MAX_CODE_DIGITS
    )


def few_values(values: Sequence[Value]) -> tuple[str, ...]:
    """The distinct values of a column with few short ones that repeat, or nothing.

    They may be personal data: only ``is_code`` says whether they can be shown.
    """
    present = [v for v in values if v is not None]
    distinct = sorted(set(present))
    if (
        len(distinct) <= MAX_CODES
        and all(len(v) <= MAX_CODE_LENGTH for v in distinct)
        and len(present) >= MIN_REPEATS * len(distinct)
    ):
        return tuple(distinct)
    return ()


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
    values: Sequence[Value], type_: ColumnType, *, coarse: bool = False, sensitive: bool = False
) -> ColumnProfile:
    """Describe a column. ``coarse`` shows free text only as general shapes (Xx Xx, 9).

    The exact shapes of free text work as a fingerprint of the rows; the general ones do not.
    ``sensitive`` columns never show a value, even one that looks like a code.
    """
    present = [v for v in values if v is not None]
    null_rate = round(1 - len(present) / len(values), 4) if values else 0.0
    codes = few_values(values)
    categorical = (
        bool(codes)
        and not sensitive
        and type_ not in (ColumnType.DATE, ColumnType.TIMESTAMP)
        and all(is_code(v) for v in codes)
    )
    shapes = Counter(mask_value(v) for v in present)
    if coarse and len(shapes) > MAX_FORMATS:
        shapes = Counter(re.sub(r"([xX9])\1+", r"\1", mask_value(v)) for v in present)
    shortened: Counter[str] = Counter()
    for shape, count in shapes.items():
        shortened[shape[:MAX_SHAPE_LENGTH]] += count
    shapes = shortened
    pattern = min(shapes, key=lambda s: (-shapes[s], s)) if shapes else None
    if categorical:
        samples = list(codes)
    elif coarse:
        samples = sorted(sorted(shapes, key=lambda s: (-shapes[s], s))[:COARSE_SAMPLES])
    else:
        samples = sorted(shapes)[:MAX_SAMPLES]
    return ColumnProfile(
        type=type_,
        null_rate=null_rate,
        distinct=len(set(present)),
        categorical=categorical,
        pattern=pattern,
        samples=tuple(samples),
        date_parts_max=None if categorical else _date_parts_max(present),
    )


def profile_table(table: Table, rows: Sequence[Mapping[str, Value]]) -> dict[str, ColumnProfile]:
    return {
        column.name: profile_column(
            [row.get(column.name) for row in rows], column.type, sensitive=column.sensitive
        )
        for column in table.columns
    }
