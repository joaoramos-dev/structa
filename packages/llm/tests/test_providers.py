"""The real provider libraries against a fake HTTP server on this machine."""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import ollama
import pytest
from google import genai
from google.genai import types

from structa_llm.client import CallSettings, ProviderError
from structa_llm.providers import OLLAMA_CONTEXT, gemini_sender, ollama_sender

KEY = "test-key-not-real"
ANSWER = '{"mappings": [], "unmatched": []}'


class FakeApi:
    def __init__(self) -> None:
        self.status = 200
        self.reply: dict[str, Any] = {}
        self.requests: list[dict[str, Any]] = []
        self.paths: list[str] = []
        api = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers["Content-Length"]))
                api.requests.append(json.loads(body))
                api.paths.append(self.path)
                payload = json.dumps(api.reply).encode()
                self.send_response(api.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, format: str, *args: object) -> None:
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"


@pytest.fixture
def api() -> Iterator[FakeApi]:
    fake = FakeApi()
    thread = threading.Thread(target=fake.server.serve_forever, daemon=True)
    thread.start()
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


def _gemini(api: FakeApi) -> genai.Client:
    options = types.HttpOptions(
        base_url=api.url, retry_options=types.HttpRetryOptions(attempts=1), timeout=10_000
    )
    return genai.Client(api_key=KEY, http_options=options)


def _reply(finish: str = "STOP") -> dict[str, Any]:
    return {
        "candidates": [
            {"content": {"role": "model", "parts": [{"text": ANSWER}]}, "finishReason": finish}
        ],
        "usageMetadata": {
            "promptTokenCount": 100,
            "candidatesTokenCount": 20,
            "thoughtsTokenCount": 30,
            "cachedContentTokenCount": 40,
        },
        "modelVersion": "gemini-helium",
    }


def test_gemini_sends_the_schema_and_counts_reasoning_as_output(api: FakeApi) -> None:
    api.reply = _reply()

    result = gemini_sender(KEY, _gemini(api))(system="rules", user="data", settings=CallSettings())

    assert (result.text, result.stop_reason) == (ANSWER, "stop")
    assert (result.usage.input_tokens, result.usage.output_tokens) == (100, 50)
    assert result.usage.cached_input_tokens == 40
    sent = api.requests[0]
    assert sent["systemInstruction"]["parts"][0]["text"] == "rules"
    assert sent["contents"][0]["parts"][0]["text"] == "data"
    config = sent["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert "mappings" in config["responseJsonSchema"]["properties"]
    # The SDK leaves this inner name in snake case; the API reads both spellings.
    assert list(config["thinkingConfig"].values()) == ["MEDIUM"]
    assert "gemini-helium" in api.paths[0]
    assert KEY not in api.paths[0]


def test_gemini_reports_a_cut_answer_and_a_blocked_prompt(api: FakeApi) -> None:
    send = gemini_sender(KEY, _gemini(api))
    api.reply = _reply("MAX_TOKENS")
    assert send(system="s", user="u", settings=CallSettings()).stop_reason == "max_tokens"

    api.reply = {"promptFeedback": {"blockReason": "SAFETY"}}
    blocked = send(system="s", user="u", settings=CallSettings())
    assert (blocked.text, blocked.stop_reason) == (None, "blocked")


def test_gemini_errors_never_show_the_key(api: FakeApi) -> None:
    api.status = 429
    api.reply = {"error": {"code": 429, "message": f"quota for {KEY}", "status": "EXHAUSTED"}}

    with pytest.raises(ProviderError, match=r"429.*wait a minute") as caught:
        gemini_sender(KEY, _gemini(api))(system="s", user="u", settings=CallSettings())

    assert KEY not in str(caught.value)


def test_gemini_names_the_limit_per_day(api: FakeApi) -> None:
    violation = {"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier", "quotaValue": "20"}
    api.status = 429
    api.reply = {
        "error": {"code": 429, "message": "quota", "details": [{"violations": [violation]}]}
    }

    with pytest.raises(ProviderError, match="limit per day"):
        gemini_sender(KEY, _gemini(api))(system="s", user="u", settings=CallSettings())


def test_ollama_sends_the_schema_and_a_context_that_fits(api: FakeApi) -> None:
    api.reply = {
        "model": "tiny",
        "message": {"role": "assistant", "content": ANSWER},
        "done": True,
        "done_reason": "stop",
        "prompt_eval_count": 100,
        "eval_count": 50,
    }
    settings = CallSettings(provider="ollama", model="tiny", thinking="off")

    result = ollama_sender(ollama.Client(host=api.url))(system="s", user="u", settings=settings)

    assert (result.text, result.stop_reason) == (ANSWER, "stop")
    assert (result.usage.input_tokens, result.usage.output_tokens) == (100, 50)
    sent = api.requests[0]
    assert "mappings" in sent["format"]["properties"]
    assert sent["options"]["num_ctx"] == OLLAMA_CONTEXT
    assert sent["think"] is False


def test_ollama_explains_a_missing_model_and_a_missing_server(api: FakeApi) -> None:
    settings = CallSettings(provider="ollama", model="tiny", thinking="off")
    api.status = 404
    api.reply = {"error": "model 'tiny' not found"}
    with pytest.raises(ProviderError, match="404: model 'tiny' not found"):
        ollama_sender(ollama.Client(host=api.url))(system="s", user="u", settings=settings)

    with pytest.raises(ProviderError, match="unreachable"):
        ollama_sender(ollama.Client(host="http://127.0.0.1:1"))(
            system="s", user="u", settings=settings
        )
