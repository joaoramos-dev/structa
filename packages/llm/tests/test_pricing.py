import pytest

from structa_llm.pricing import TokenUsage, cost_usd, price_of


def test_cost_adds_every_kind_of_token_at_the_model_price() -> None:
    usage = TokenUsage(input_tokens=3_000_000, output_tokens=100_000, cached_input_tokens=1_000_000)

    assert cost_usd(price_of("gemini", "gemini-helium"), usage) == pytest.approx(3 + 0.75 + 0.075)


def test_an_unknown_model_is_priced_conservatively() -> None:
    usage = TokenUsage(1000, 1000)
    known = cost_usd(price_of("gemini", "gemini-helium"), usage)

    assert cost_usd(price_of("gemini", "some-future-model"), usage) > known


def test_a_local_model_costs_nothing() -> None:
    assert cost_usd(price_of("ollama", "any"), TokenUsage(10**6, 10**6)) == 0
