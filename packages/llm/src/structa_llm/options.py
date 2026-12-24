"""Command-line options for calling a model, shared by every command that does."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from structa_llm.client import CallSettings, NoAnswerError, RawResult, Sender
from structa_llm.providers import GEMINI_NOTICE, gemini_sender, ollama_sender
from structa_llm.settings import read_setting


def add_model_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--provider", choices=["gemini", "ollama"], default="gemini")
    parser.add_argument("--model", default="gemini-helium")
    parser.add_argument(
        "--thinking",
        choices=["off", "minimal", "low", "medium", "high", "xhigh"],
        default="medium",
    )


def add_call_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--accept-data-use", action="store_true", help="you read what the Gemini free tier keeps"
    )
    parser.add_argument("--offline", action="store_true", help="answer only from the cache")


def api_key(env_file: Path) -> str:
    key = read_setting("GEMINI_API_KEY", env_file)
    if not key:
        raise SystemExit("GEMINI_API_KEY is not set (see .env.example)")
    return key


def offline_sender(*, system: str, user: str, settings: CallSettings) -> RawResult:
    raise NoAnswerError("cache miss with --offline: this run needs calls to the model")


def sender_for(provider: str, *, offline: bool, accept_data_use: bool) -> Sender:
    if offline:
        return offline_sender
    if provider == "ollama":
        return ollama_sender()
    if not accept_data_use:
        raise SystemExit(f"{GEMINI_NOTICE}\nTo go on, run again with --accept-data-use.")
    print(GEMINI_NOTICE, file=sys.stderr)
    return gemini_sender(api_key(Path(".env")))
