"""The mapping call: cache first, then the cap, then the Claude API (ADR 0005)."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any, Literal, Protocol

from pydantic import ValidationError

from structa_core.prompt import TableAnswer
from structa_llm.budget import Budget
from structa_llm.cache import ResponseCache
from structa_llm.pricing import TokenUsage, cost_usd, price_of

if TYPE_CHECKING:
    import anthropic

FALLBACK_BETA = "server-side-fallback-2026-07-01"


@dataclass(frozen=True)
class CallSettings:
    model: str = "claude-opus-5-5"
    effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    max_tokens: int = 32_000


@dataclass(frozen=True)
class RawResult:
    text: str | None
    stop_reason: str
    served_by: str
    usage: tuple[TokenUsage, ...]
    latency_s: float


@dataclass(frozen=True)
class Completion:
    answer: TableAnswer | None
    problem: str | None
    stop_reason: str
    served_by: str
    usage: tuple[TokenUsage, ...]
    cost_usd: float
    latency_s: float
    cached: bool


class Sender(Protocol):
    def __call__(self, *, system: str, user: str, settings: CallSettings) -> RawResult: ...


def worst_case_usd(system: str, user: str, settings: CallSettings) -> float:
    # Two characters per token overestimates the input; every output token is assumed used.
    price = price_of(settings.model)
    input_tokens = (len(system) + len(user)) / 2
    return (input_tokens * price.input + settings.max_tokens * price.output) / 1_000_000


def _parse(text: str | None, stop_reason: str) -> tuple[TableAnswer | None, str | None]:
    if stop_reason != "end_turn":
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
    ) -> None:
        self.sender = sender
        self.cache = cache
        self.budget = budget
        self.settings = settings
        self.prompt_version = prompt_version

    def _key(self, system: str, user: str) -> str:
        return self.cache.key(
            {
                "model": self.settings.model,
                "effort": self.settings.effort,
                "max_tokens": self.settings.max_tokens,
                "fallbacks": "default",
                "prompt_version": self.prompt_version,
                "schema": TableAnswer.model_json_schema(),
                "system": system,
                "user": user,
            }
        )

    def complete(self, system: str, user: str, label: str = "") -> Completion:
        key = self._key(system, user)
        record = self.cache.get(key)
        cached = record is not None
        if record is None:
            self.budget.check(worst_case_usd(system, user, self.settings))
            raw = self.sender(system=system, user=user, settings=self.settings)
            cost = cost_usd(raw.usage)
            self.budget.charge(cost, label)
            record = {
                "model": self.settings.model,
                "effort": self.settings.effort,
                "prompt_version": self.prompt_version,
                "text": raw.text,
                "stop_reason": raw.stop_reason,
                "served_by": raw.served_by,
                "usage": [asdict(u) for u in raw.usage],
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
            usage=tuple(TokenUsage(**u) for u in record["usage"]),
            cost_usd=float(record["cost_usd"]),
            latency_s=float(record["latency_s"]),
            cached=cached,
        )


def _usage(message: Any) -> tuple[TokenUsage, ...]:
    usage = message.usage
    attempts = usage.iterations or [usage]
    return tuple(
        TokenUsage(
            model=getattr(entry, "model", None) or message.model,
            input_tokens=entry.input_tokens or 0,
            output_tokens=entry.output_tokens or 0,
            cache_creation_input_tokens=entry.cache_creation_input_tokens or 0,
            cache_read_input_tokens=entry.cache_read_input_tokens or 0,
        )
        for entry in attempts
    )


def anthropic_sender(client: anthropic.Anthropic | None = None) -> Sender:
    """Real calls. Credentials come from `ant auth login` or ANTHROPIC_API_KEY."""
    import anthropic
    from anthropic.types.beta import BetaJSONOutputFormatParam, BetaOutputConfigParam

    clients: list[anthropic.Anthropic] = [client] if client is not None else []
    answer_format: BetaJSONOutputFormatParam = {
        "type": "json_schema",
        "schema": TableAnswer.model_json_schema(),
    }

    def send(*, system: str, user: str, settings: CallSettings) -> RawResult:
        if not clients:  # created on first use, so cached runs need no credentials
            clients.append(anthropic.Anthropic(max_retries=4))
        config: BetaOutputConfigParam = {"effort": settings.effort, "format": answer_format}
        started = time.perf_counter()
        with clients[0].beta.messages.stream(
            model=settings.model,
            max_tokens=settings.max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config=config,
            betas=[FALLBACK_BETA],
            fallbacks="default",
        ) as stream:
            message = stream.get_final_message()
        texts = [block.text for block in message.content if block.type == "text"]
        return RawResult(
            text="".join(texts) if texts else None,
            stop_reason=str(message.stop_reason),
            served_by=message.model,
            usage=_usage(message),
            latency_s=time.perf_counter() - started,
        )

    return send
