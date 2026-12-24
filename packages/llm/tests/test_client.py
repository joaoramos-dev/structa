from dataclasses import replace
from pathlib import Path

import pytest

from structa_core.prompt import TableAnswer
from structa_llm.budget import Budget, BudgetExceededError, FileLedger
from structa_llm.cache import ResponseCache
from structa_llm.client import CallSettings, MappingClient, ProviderError, RawResult
from structa_llm.pricing import TokenUsage

ANSWER = '{"mappings": [], "unmatched": []}'


class FakeSender:
    def __init__(self, result: RawResult) -> None:
        self.result = result
        self.calls = 0

    def __call__(self, *, system: str, user: str, settings: CallSettings) -> RawResult:
        self.calls += 1
        return self.result


def ok(text: str | None = ANSWER, stop: str = "stop") -> RawResult:
    return RawResult(
        text=text,
        stop_reason=stop,
        served_by="gemini-helium",
        usage=TokenUsage(1000, 500),
        latency_s=1.5,
    )


def make(tmp_path: Path, sender: FakeSender, run_limit: float = 3.0) -> MappingClient:
    return MappingClient(
        sender=sender,
        cache=ResponseCache(tmp_path / "cache"),
        budget=Budget(
            run_limit_usd=run_limit, total_limit_usd=30.0, ledger=FileLedger(tmp_path / "l.jsonl")
        ),
        settings=CallSettings(max_tokens=1000),
        prompt_version="1",
    )


def test_first_call_is_paid_and_cached_second_is_free(tmp_path: Path) -> None:
    sender = FakeSender(ok())
    client = make(tmp_path, sender)
    first = client.complete("system", "user")
    assert first.answer == TableAnswer(mappings=[], unmatched=[])
    assert not first.cached and first.cost_usd > 0
    second = client.complete("system", "user")
    assert second.cached and second.answer == first.answer
    assert sender.calls == 1
    assert client.budget.run_spent_usd == pytest.approx(first.cost_usd)


def test_a_repeat_is_a_new_call(tmp_path: Path) -> None:
    sender = FakeSender(ok())
    client = make(tmp_path, sender)
    client.complete("system", "user")
    client.settings = replace(client.settings, repeat=2)
    assert not client.complete("system", "user").cached
    assert sender.calls == 2


def test_a_blocked_answer_has_no_mapping_but_still_costs(tmp_path: Path) -> None:
    client = make(tmp_path, FakeSender(ok(text=None, stop="safety")))
    completion = client.complete("system", "user")
    assert completion.answer is None
    assert completion.stop_reason == "safety"
    assert completion.cost_usd > 0


def test_unparseable_text_has_no_answer(tmp_path: Path) -> None:
    completion = make(tmp_path, FakeSender(ok(text='{"mappings": ['))).complete("s", "u")
    assert completion.answer is None
    assert completion.problem is not None


def test_the_cap_stops_the_call_before_it_is_sent(tmp_path: Path) -> None:
    sender = FakeSender(ok())
    client = make(tmp_path, sender, run_limit=0.001)
    with pytest.raises(BudgetExceededError):
        client.complete("system", "user")
    assert sender.calls == 0


def test_a_provider_error_is_not_cached(tmp_path: Path) -> None:
    class Down(FakeSender):
        def __call__(self, *, system: str, user: str, settings: CallSettings) -> RawResult:
            raise ProviderError("down")

    client = make(tmp_path, Down(ok()))
    with pytest.raises(ProviderError):
        client.complete("system", "user")
    client.sender = FakeSender(ok())
    assert not client.complete("system", "user").cached


class Entries:
    """A ledger that keeps reservations, as the agent's does."""

    def __init__(self) -> None:
        self.usd: list[float] = []

    def spent(self) -> float:
        return sum(self.usd)

    def reserve(self, usd: float, label: str) -> int:
        self.usd.append(usd)
        return len(self.usd) - 1

    def settle(self, entry: int, usd: float, label: str) -> None:
        self.usd[entry] = usd


@pytest.mark.parametrize(
    ("failure", "kept"), [(ProviderError("busy"), False), (KeyboardInterrupt(), True)]
)
def test_only_an_interrupted_call_keeps_its_reservation(
    tmp_path: Path, failure: BaseException, kept: bool
) -> None:
    def sender(**_: object) -> RawResult:
        raise failure

    ledger = Entries()
    client = make(tmp_path, FakeSender(ok()))
    client.sender = sender
    client.budget = Budget(run_limit_usd=3, total_limit_usd=3, ledger=ledger)
    with pytest.raises(type(failure)):
        client.complete("system", "user")
    assert (ledger.spent() > 0) is kept
