"""Small, explicit value encoders used by the system renderers."""

from __future__ import annotations

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from structa_core.transforms import Value


def text(value: object | None) -> Value:
    return None if value is None else str(value)


def money(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01')):f}"


def cents(value: Decimal) -> str:
    return str(int((value * 100).to_integral_value(rounding=ROUND_HALF_UP)))


def rounded(value: Decimal, ndigits: int) -> str:
    quantum = Decimal(1).scaleb(-ndigits)
    return f"{value.quantize(quantum, rounding=ROUND_HALF_UP):f}"


def flag(value: bool, yes: str, no: str) -> str:
    return yes if value else no


def boolean(value: bool) -> str:
    return "true" if value else "false"


def iso_date(value: date | None) -> Value:
    return None if value is None else value.isoformat()


def iso_ts(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def strf(value: date | datetime | None, pattern: str) -> Value:
    return None if value is None else value.strftime(pattern)
