import json
import logging
import secrets
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

from structa_llm.budget import Budget, FileLedger
from structa_llm.cache import ResponseCache
from structa_llm.client import CallSettings, MappingClient, ProviderError, RawResult
from structa_llm.pricing import TokenUsage
from structa_llm.trace import LangfuseTrace, langfuse_trace, new_trace_id

COLUMN = "cpf_do_cliente"
ANSWER = json.dumps({"mappings": [], "unmatched": []})


class Memory(SpanExporter):
    def __init__(self) -> None:
        self.spans: list[ReadableSpan] = []

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        self.spans.extend(spans)
        return SpanExportResult.SUCCESS

    def text(self) -> str:
        return "\n".join(span.to_json() for span in self.spans)


@pytest.fixture
def exporter() -> Memory:
    return Memory()


@pytest.fixture
def trace(exporter: Memory, monkeypatch: pytest.MonkeyPatch) -> LangfuseTrace:
    # The library keeps one client per public key, so every test has its own.
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", f"pk-lf-{secrets.token_hex(8)}")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")
    return langfuse_trace(new_trace_id(), exporter=exporter)


def client(tmp_path: Path, trace: LangfuseTrace, result: RawResult | Exception) -> MappingClient:
    def sender(*, system: str, user: str, settings: CallSettings) -> RawResult:
        if isinstance(result, Exception):
            raise result
        return result

    ledger = FileLedger(tmp_path / "ledger.jsonl")
    return MappingClient(
        sender=sender,
        cache=ResponseCache(tmp_path / "cache"),
        budget=Budget(run_limit_usd=5, total_limit_usd=5, ledger=ledger),
        settings=CallSettings(max_tokens=1000),
        prompt_version="7",
        trace=trace,
    )


def test_a_call_reports_cost_and_tokens_and_no_content(
    tmp_path: Path, trace: LangfuseTrace, exporter: Memory
) -> None:
    raw = RawResult(ANSWER, "stop", "gemini-helium", TokenUsage(1000, 500), 1.5)
    calls = client(tmp_path, trace, raw)
    with trace.step("propose") as facts:
        facts["mappings"] = 3
        paid = calls.complete(f"system {COLUMN}", f"user {COLUMN}", label=f"{COLUMN}/propose")
        calls.complete(f"system {COLUMN}", f"user {COLUMN}", label=f"{COLUMN}/propose")
    trace.close()

    first, second, step = exporter.spans
    assert [first.name, second.name, step.name] == ["model call", "model call", "propose"]
    assert first.parent is not None and first.parent.span_id == step.context.span_id
    assert f"{step.context.trace_id:032x}" == trace.trace_id
    assert attribute(first, "usage_details") == {"input": 1000, "output": 500}
    assert attribute(first, "cost_details") == {"total": paid.cost_usd}
    # The answer came from the cache: paid once, counted once.
    assert attribute(second, "cost_details") == {"total": 0.0}
    assert "prompt_version" in first.to_json()
    assert COLUMN not in exporter.text() and "unmatched" not in exporter.text()


def attribute(span: ReadableSpan, name: str) -> Any:
    found = [v for k, v in (span.attributes or {}).items() if k.endswith(name)]
    assert len(found) == 1, sorted(span.attributes or {})
    return json.loads(str(found[0]))


def test_an_error_is_reported_by_its_type_only(
    tmp_path: Path, trace: LangfuseTrace, exporter: Memory
) -> None:
    calls = client(tmp_path, trace, ProviderError(f"rejected: {COLUMN}"))
    with pytest.raises(ProviderError), trace.step("propose"):
        calls.complete("system", "user")
    trace.close()
    assert len(exporter.spans) == 2
    assert "ProviderError" in exporter.text() and COLUMN not in exporter.text()


def test_a_broken_tracer_never_stops_the_work(caplog: pytest.LogCaptureFixture) -> None:
    class Broken:
        def __getattr__(self, name: str) -> Any:
            raise RuntimeError(COLUMN)

    trace = LangfuseTrace(Broken(), new_trace_id())  # type: ignore[arg-type]
    done = []
    with caplog.at_level(logging.WARNING), trace.step("propose") as facts:
        facts["mappings"] = 1
        done.append(True)
    trace.close()
    assert done == [True]
    assert "RuntimeError" in caplog.text and COLUMN not in caplog.text


def test_missing_keys_are_named(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    with pytest.raises(SystemExit, match="LANGFUSE_PUBLIC_KEY"):
        langfuse_trace(new_trace_id())
