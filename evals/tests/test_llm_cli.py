import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from structa_evals import cli
from structa_llm import options
from structa_llm.client import CallSettings, RawResult, Sender
from structa_llm.pricing import TokenUsage

ROOT = Path(__file__).resolve().parents[2]
KEY = "test-key-not-real"
Run = Callable[..., int]


@pytest.fixture
def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Run:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    (tmp_path / "configs").mkdir()
    shutil.copy(ROOT / "evals/configs/baseline.json", tmp_path / "configs/baseline.json")

    def call(*args: str) -> int:
        paths = ["--datasets", str(ROOT / "datasets"), "--config", "configs/baseline.json"]
        return cli.main(["llm", *paths, "--reports", "reports", "--llm-root", "llm", *args])

    return call


def _fake_sender(key: str) -> Sender:
    def send(*, system: str, user: str, settings: CallSettings) -> RawResult:
        text = '{"mappings": [], "unmatched": []}'
        return RawResult(text, "stop", settings.model, TokenUsage(2000, 500), 0.5)

    return send


def _files(folder: Path) -> dict[Path, bytes]:
    return {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_nothing_is_sent_before_the_privacy_notice_is_accepted(run: Run) -> None:
    with pytest.raises(SystemExit) as stopped:
        run()
    message = str(stopped.value)
    assert "improve its products" in message
    assert "confidential" in message
    assert "--accept-data-use" in message


def test_a_missing_key_is_explained(run: Run) -> None:
    with pytest.raises(SystemExit, match="GEMINI_API_KEY is not set"):
        run("--accept-data-use")


def test_offline_never_calls(run: Run) -> None:
    with pytest.raises(SystemExit, match="cache miss"):
        run("--offline")


def test_dev_freezes_the_settings_that_test_must_use(
    run: Run, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(options, "gemini_sender", _fake_sender)
    (tmp_path / ".env").write_text(f"GEMINI_API_KEY={KEY}\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="run the dev split first"):
        run("--accept-data-use", "--split", "test")
    with pytest.raises(SystemExit, match="test split runs once"):
        run("--accept-data-use", "--split", "test", "--repeat", "2")

    assert run("--accept-data-use", "--repeat", "3") == 0
    report = json.loads((tmp_path / "reports/llm-single/dev.json").read_text(encoding="utf-8"))
    assert len(report["repeats"]) == 3
    with pytest.raises(SystemExit, match=r"differ from the frozen dev run in .*thinking"):
        run("--accept-data-use", "--split", "test", "--thinking", "low")

    # Everything comes back from the cache, byte for byte, without a key.
    (tmp_path / ".env").unlink()
    before = _files(tmp_path)
    assert run("--offline", "--repeat", "3") == 0
    assert _files(tmp_path) == before
    assert not [path for path, content in before.items() if KEY.encode() in content]
