import pytest

from structa_llm.pricing import TokenUsage, cost_usd


def test_cost_adds_every_kind_of_token_at_the_model_price() -> None:
    usage = TokenUsage(
        model="claude-opus-5-5",
        input_tokens=1_000_000,
        output_tokens=100_000,
        cache_creation_input_tokens=0,
        cache_read_input_tokens=1_000_000,
    )
    assert cost_usd([usage]) == pytest.approx(4.0 + 2.0 + 0.20)


def test_each_attempt_is_priced_at_the_model_that_ran_it() -> None:
    attempts = [
        TokenUsage("claude-opus-5-5", 1_000_000, 0, 0, 0),
        TokenUsage("claude-sonnet-5-5", 1_000_000, 0, 0, 0),
    ]
    assert cost_usd(attempts) == pytest.approx(4.0 + 2.0)


def test_an_unknown_model_is_priced_conservatively() -> None:
    known = cost_usd([TokenUsage("claude-opus-5-5", 1000, 1000, 0, 0)])
    unknown = cost_usd([TokenUsage("some-future-model", 1000, 1000, 0, 0)])
    assert unknown > known
