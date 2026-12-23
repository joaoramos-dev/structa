"""Senders: one function per provider that turns a request into a RawResult (ADR 0006).

Both constrain the answer to the JSON schema of TableAnswer. That is a convenience, not a
guarantee: the client parses the text again and code validates every id and transform.
"""

from __future__ import annotations

import time

import httpx
import ollama
from google import genai
from google.genai import errors, types

from structa_core.prompt import TableAnswer
from structa_llm.client import COMPLETE, CallSettings, ProviderError, RawResult, Sender
from structa_llm.pricing import TokenUsage

TIMEOUT_S = 600
# Ollama cuts a prompt that does not fit its context, without an error.
OLLAMA_CONTEXT = 32_768

GEMINI_NOTICE = (
    "On the free tier of the Gemini API, Google may use what you send to improve its products, "
    "including review by people. Structa sends table and column names, descriptions, masked "
    "samples and short codes. Do not use it with confidential data."
)


def _limit_hint(error: errors.APIError) -> str:
    """Say which limit was hit: Google names it only inside the details of the error."""
    if "PerDay" in str(error.details):
        return (
            " Structa: this is the limit per day; it resets at midnight Pacific time."
            " Answers so far are cached, so running again resumes."
        )
    return " Structa: wait a minute and run again; answers so far are cached."


def gemini_sender(api_key: str, client: genai.Client | None = None) -> Sender:
    """Calls to the Gemini API with the user's own key."""
    api = client or genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=TIMEOUT_S * 1000,
            # Waits long enough for a limit per minute to reset.
            retry_options=types.HttpRetryOptions(attempts=5, initial_delay=5.0, max_delay=60.0),
        ),
    )

    def send(*, system: str, user: str, settings: CallSettings) -> RawResult:
        if settings.thinking == "off":
            raise ValueError("Gemini models always reason; choose minimal or more")
        started = time.perf_counter()
        try:
            response = api.models.generate_content(
                model=settings.model,
                contents=user,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    max_output_tokens=settings.max_tokens,
                    response_mime_type="application/json",
                    response_json_schema=TableAnswer.model_json_schema(),
                    thinking_config=types.ThinkingConfig(
                        thinking_level=types.ThinkingLevel(settings.thinking.upper())
                    ),
                ),
            )
        except errors.APIError as exc:
            hint = _limit_hint(exc) if exc.code == 429 else ""
            detail = str(exc.message).replace(api_key, "[key]") if api_key else str(exc.message)
            raise ProviderError(f"Gemini API error {exc.code}: {detail}{hint}") from None
        except httpx.HTTPError as exc:
            raise ProviderError(f"Gemini API unreachable: {type(exc).__name__}") from None

        usage = response.usage_metadata or types.GenerateContentResponseUsageMetadata()
        candidate = response.candidates[0] if response.candidates else None
        reason = candidate.finish_reason if candidate else None
        if reason is None:
            stop_reason = "blocked"
        else:
            stop_reason = COMPLETE if reason is types.FinishReason.STOP else reason.value.lower()
        return RawResult(
            text=response.text if candidate else None,
            stop_reason=stop_reason,
            served_by=response.model_version or settings.model,
            usage=TokenUsage(
                input_tokens=usage.prompt_token_count or 0,
                output_tokens=(usage.candidates_token_count or 0)
                + (usage.thoughts_token_count or 0),
                cached_input_tokens=usage.cached_content_token_count or 0,
            ),
            latency_s=time.perf_counter() - started,
        )

    return send


def ollama_sender(client: ollama.Client | None = None) -> Sender:
    """Calls to an Ollama server: OLLAMA_HOST, or this machine. Experimental, not measured."""
    server = client or ollama.Client(timeout=TIMEOUT_S)

    def send(*, system: str, user: str, settings: CallSettings) -> RawResult:
        started = time.perf_counter()
        try:
            response = server.chat(
                model=settings.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                format=TableAnswer.model_json_schema(),
                think=False if settings.thinking == "off" else None,
                options={
                    "num_ctx": OLLAMA_CONTEXT,
                    "num_predict": settings.max_tokens,
                    "temperature": 0,
                    "seed": settings.repeat,
                },
            )
        except ollama.ResponseError as exc:
            raise ProviderError(f"Ollama error {exc.status_code}: {exc.error}") from None
        except (ConnectionError, httpx.HTTPError) as exc:
            raise ProviderError(f"Ollama unreachable: {type(exc).__name__}") from None
        return RawResult(
            text=response.message.content or None,
            stop_reason=response.done_reason or "unknown",
            served_by=response.model or settings.model,
            usage=TokenUsage(response.prompt_eval_count or 0, response.eval_count or 0),
            latency_s=time.perf_counter() - started,
        )

    return send
