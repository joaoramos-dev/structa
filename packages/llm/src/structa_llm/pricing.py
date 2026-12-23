"""What a call costs, from the token counts the provider reports (ADR 0006)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Provider = Literal["gemini", "ollama"]


@dataclass(frozen=True)
class Price:
    """US dollars per million tokens. Output includes reasoning tokens."""

    input: float
    output: float
    cached_input: float


# Google's paid prices, checked 2026-12-21. Calls on the free tier are not charged, but the
# API does not say which tier answered, so every call counts at the paid price.
GEMINI_PRICES: dict[str, Price] = {
    "gemini-helium": Price(1.50, 7.50, 0.075),
}
# A Gemini model without a price here counts above the most expensive one listed by Google.
UNKNOWN = Price(5.0, 25.0, 5.0)
LOCAL = Price(0.0, 0.0, 0.0)


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int = 0  # part of input_tokens


def price_of(provider: Provider, model: str) -> Price:
    return LOCAL if provider == "ollama" else GEMINI_PRICES.get(model, UNKNOWN)


def cost_usd(price: Price, usage: TokenUsage) -> float:
    fresh = usage.input_tokens - usage.cached_input_tokens
    total = (
        fresh * price.input
        + usage.cached_input_tokens * price.cached_input
        + usage.output_tokens * price.output
    )
    return round(total / 1_000_000, 6)
