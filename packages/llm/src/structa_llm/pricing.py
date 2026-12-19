"""What a call costs, from the token counts the API reports (ADR 0005)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Price:
    """US dollars per million tokens."""

    input: float
    output: float
    cache_write: float
    cache_read: float


# Anthropic list prices, checked 2026-12-19. Cache writes are 1.25x input (5-minute TTL).
PRICES: dict[str, Price] = {
    "claude-opus-5-5": Price(4.0, 20.0, 5.0, 0.20),
    "claude-sonnet-5-5": Price(2.0, 10.0, 2.5, 0.10),
    "claude-haiku-5-5": Price(0.10, 0.50, 0.125, 0.01),
    "claude-opus-5": Price(5.0, 25.0, 6.25, 0.50),
    "claude-opus-4-8": Price(5.0, 25.0, 6.25, 0.50),
}
# A model we cannot price (a fallback we did not expect) counts at the top tier.
UNKNOWN = Price(10.0, 50.0, 12.5, 1.0)


@dataclass(frozen=True)
class TokenUsage:
    model: str
    input_tokens: int
    output_tokens: int
    cache_creation_input_tokens: int
    cache_read_input_tokens: int


def price_of(model: str) -> Price:
    return PRICES.get(model, UNKNOWN)


def cost_usd(attempts: Sequence[TokenUsage]) -> float:
    total = 0.0
    for usage in attempts:
        price = price_of(usage.model)
        total += (
            usage.input_tokens * price.input
            + usage.output_tokens * price.output
            + usage.cache_creation_input_tokens * price.cache_write
            + usage.cache_read_input_tokens * price.cache_read
        ) / 1_000_000
    return round(total, 6)
