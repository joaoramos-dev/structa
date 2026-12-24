"""The mapping call: cache first, then the cap, then the provider (ADR 0006)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal, Protocol

from pydantic import ValidationError

from structa_core.prompt import TableAnswer
from structa_llm.budget import Budget
from structa_llm.cache import ResponseCache
from structa_llm.pricing import Provider, TokenUsage, cost_usd, price_of
from structa_llm.trace import NoTrace, Trace

# The stop reason of a complete answer, whatever the provider calls it.
COMPLETE = "stop"

Thinking = Literal["off", "minimal", "low", "medium", "high", "xhigh"]


class ProviderError(RuntimeError):
    """The provider did not answer. Nothing was cached, so running again resumes here."""


class NoAnswerError(ProviderError):
    """Offline, and the cache has no answer to this request."""


@dataclass(frozen=True)
class CallSettings:
    provider: Provider = "gemini"
    model: str = "gemini-helium"
    thinking: Thinking = "medium"
    max_tokens: int = 32_000  # answer and reasoning together
    repeat: int = 1  # the same request again, to measure how much answers vary


@dataclass(frozen=True)
class RawResult:
    text: str | None
    stop_reason: str
    served_by: str
    usage: TokenUsage
    latency_s: float


@dataclass(frozen=True)
class Completion:
    answer: TableAnswer | None
    problem: str | None
    stop_reason: str
    served_by: str
    usage: TokenUsage
    cost_usd: float
    latency_s: float
    cached: bool


class Sender(Protocol):
    def __call__(self, *, system: str, user: str, settings: CallSettings) -> RawResult: ...


def worst_case_usd(system: str, user: str, settings: CallSettings) -> float:
    # Two characters per token overestimates the input; every output token is assumed used.
    usage = TokenUsage((len(system) + len(user)) // 2, settings.max_tokens)
    return cost_usd(price_of(settings.provider, settings.model), usage)


def _parse(text: str | None, stop_reason: str) -> tuple[TableAnswer | None, str | None]:
    if stop_reason != COMPLETE:
        return None, f"stopped with {stop_reason}"
    if text is None:
        return None, "no text in the response"
    try:
        return TableAnswer.model_validate_json(text), None
    except ValidationError as exc:
        return None, f"answer does not match the schema: {str(exc).splitlines()[0]}"


class MappingClient:
    def __init__(
        self,
        *,
        sender: Sender,
        cache: ResponseCache,
        budget: Budget,
        settings: CallSettings,
        prompt_version: str,
        trace: Trace | None = None,
    ) -> None:
        self.sender = sender
        self.cache = cache
        self.budget = budget
        self.settings = settings
        self.prompt_version = prompt_version
        self.trace: Trace = trace or NoTrace()

    def _key(self, system: str, user: str) -> str:
        return self.cache.key(
            {
                **asdict(self.settings),
                "prompt_version": self.prompt_version,
                "schema": TableAnswer.model_json_schema(),
                "system": system,
                "user": user,
            }
        )

    def complete(self, system: str, user: str, label: str = "") -> Completion:
        settings = self.settings
        details = {
            "provider": settings.provider,
            "thinking": settings.thinking,
            "max_tokens": settings.max_tokens,
            "prompt_version": self.prompt_version,
        }
        with self.trace.call(settings.model, details) as facts:
            completion = self._complete(system, user, label)
            facts["cached"] = completion.cached
            facts["usable"] = completion.answer is not None
            if not completion.cached:  # a cached answer was paid for, and traced, before
                facts["usd"] = completion.cost_usd
                facts["input_tokens"] = completion.usage.input_tokens
                facts["output_tokens"] = completion.usage.output_tokens
        return completion

    def _complete(self, system: str, user: str, label: str) -> Completion:
        key = self._key(system, user)
        record = self.cache.get(key)
        cached = record is not None
        if record is None:
            entry = self.budget.reserve(worst_case_usd(system, user, self.settings), label)
            try:
                raw = self.sender(system=system, user=user, settings=self.settings)
            except Exception:  # an interruption keeps the reservation: it may have been paid
                self.budget.settle(entry, 0.0, label)
                raise
            cost = cost_usd(price_of(self.settings.provider, self.settings.model), raw.usage)
            self.budget.settle(entry, cost, label)
            record = {
                **asdict(self.settings),
                "prompt_version": self.prompt_version,
                "text": raw.text,
                "stop_reason": raw.stop_reason,
                "served_by": raw.served_by,
                "usage": asdict(raw.usage),
                "cost_usd": cost,
                "latency_s": round(raw.latency_s, 3),
            }
            self.cache.put(key, record)
        answer, problem = _parse(record["text"], record["stop_reason"])
        return Completion(
            answer=answer,
            problem=problem,
            stop_reason=record["stop_reason"],
            served_by=record["served_by"],
            usage=TokenUsage(**record["usage"]),
            cost_usd=float(record["cost_usd"]),
            latency_s=float(record["latency_s"]),
            cached=cached,
        )
