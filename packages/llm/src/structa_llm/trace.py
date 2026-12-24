"""Optional tracing to Langfuse: what ran, for how long, at what cost (ADR 0008).

Only names fixed in our code, model settings and numbers leave the machine. Table and
column names, codes, samples, prompts, answers, folder and thread names never do, and
neither do error messages, which can quote them: an error is reported by its type.
"""

from __future__ import annotations

import logging
import secrets
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager
from typing import TYPE_CHECKING, Any, Protocol

from structa_llm.settings import read_setting

if TYPE_CHECKING:
    from langfuse import Langfuse
    from opentelemetry.sdk.trace.export import SpanExporter

log = logging.getLogger(__name__)

Facts = dict[str, int | float | bool | str]


class Trace(Protocol):
    """``step`` and ``call`` yield a dict; what is in it at the end is recorded."""

    def step(self, name: str) -> AbstractContextManager[Facts]: ...
    def call(
        self, model: str, settings: Mapping[str, str | int]
    ) -> AbstractContextManager[Facts]: ...
    def close(self) -> None: ...


class NoTrace:
    @contextmanager
    def step(self, name: str) -> Iterator[Facts]:
        yield {}

    @contextmanager
    def call(self, model: str, settings: Mapping[str, str | int]) -> Iterator[Facts]:
        yield {}

    def close(self) -> None:
        return


def new_trace_id() -> str:
    """Random, so it says nothing about the migration. Every process of one shares it."""
    return secrets.token_hex(16)


class LangfuseTrace:
    def __init__(self, client: Langfuse, trace_id: str) -> None:
        self.client = client
        self.trace_id = trace_id
        self.open: list[Any] = []

    @staticmethod
    def _safely(action: Callable[[], Any]) -> Any:
        # Tracing is a convenience: whatever breaks in it, the migration goes on.
        try:
            return action()
        except Exception as exc:
            log.warning("tracing failed (%s); going on without it", type(exc).__name__)
            return None

    def _start(self, name: str, **details: Any) -> Any:
        if self.open:
            return self.open[-1].start_observation(name=name, **details)
        return self.client.start_observation(
            trace_context={"trace_id": self.trace_id}, name=name, **details
        )

    @contextmanager
    def _observe(
        self, name: str, finish: Callable[[Any, Facts], Any], **details: Any
    ) -> Iterator[Facts]:
        # Not Langfuse's own context manager: it would record the message of an exception.
        span = self._safely(lambda: self._start(name, **details))
        if span is not None:
            self.open.append(span)
        facts: Facts = {}
        failure: str | None = None
        try:
            yield facts
        except BaseException as exc:
            failure = type(exc).__name__
            raise
        finally:
            if span is not None:
                self.open.pop()
                self._safely(lambda: finish(span, facts))
                if failure:
                    self._safely(lambda: span.update(level="ERROR", status_message=failure))
                self._safely(lambda: span.end())

    def step(self, name: str) -> AbstractContextManager[Facts]:
        return self._observe(name, lambda span, facts: span.update(metadata=facts))

    def call(self, model: str, settings: Mapping[str, str | int]) -> AbstractContextManager[Facts]:
        def finish(span: Any, facts: Facts) -> None:
            usage = {"input": facts.pop("input_tokens", 0), "output": facts.pop("output_tokens", 0)}
            span.update(
                metadata=facts,
                usage_details=usage,
                cost_details={"total": facts.pop("usd", 0.0)},
            )

        return self._observe(
            "model call", finish, as_type="generation", model=model, model_parameters=dict(settings)
        )

    def close(self) -> None:
        self._safely(lambda: self.client.flush())


def langfuse_trace(trace_id: str, *, exporter: SpanExporter | None = None) -> LangfuseTrace:
    """Needs LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY, in the environment or in .env."""
    public = read_setting("LANGFUSE_PUBLIC_KEY")
    secret = read_setting("LANGFUSE_SECRET_KEY")
    if not public or not secret:
        raise SystemExit("LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are not set (.env.example)")
    # Imported here: slow, and most runs do not trace.
    from langfuse import Langfuse
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider

    client = Langfuse(
        public_key=public,
        secret_key=secret,
        base_url=read_setting("LANGFUSE_BASE_URL") or "https://cloud.langfuse.com",
        timeout=5,
        environment="structa",
        # A provider of our own: nothing another library traces goes along, and the
        # resource does not pick up the machine's OpenTelemetry variables.
        tracer_provider=TracerProvider(resource=Resource({"service.name": "structa"})),
        span_exporter=exporter,
    )
    return LangfuseTrace(client, trace_id)
