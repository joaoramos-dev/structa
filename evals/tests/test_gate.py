import json
from pathlib import Path

import pytest

from structa_evals import cli
from structa_evals.gate import Score, judge, missing, render

MINIMUM = {
    "repeats": 1,
    "mappings": {"min_hits": 8, "total": 10},
    "decisions": {"min_hits": 15, "total": 20},
}
ROOT = Path(__file__).parents[2]


def test_the_minimum_itself_passes_and_one_less_fails() -> None:
    assert all(v.passed for v in judge("dev", Score((8, 10), (15, 20)), MINIMUM))
    mappings, decisions = judge("dev", Score((7, 10), (15, 20)), MINIMUM)
    assert not mappings.passed and "QUALITY DROPPED: mappings 7/10, minimum 8" in mappings.text
    assert decisions.passed


def test_inventing_links_fails_even_with_every_right_mapping_found() -> None:
    mappings, decisions = judge("dev", Score((10, 10), (14, 20)), MINIMUM)
    assert mappings.passed and not decisions.passed


def test_another_total_is_not_compared() -> None:
    verdict = judge("dev", Score((9, 9), (20, 20)), MINIMUM)[0]
    assert not verdict.passed and "over 9" in verdict.text


def test_missing_answers_do_not_read_as_low_quality() -> None:
    text = render([missing("dev", "cache miss")])
    assert "NO ANSWERS" in text and "QUALITY" not in text and text.endswith("gate failed")


def _gate(*args: str) -> int:
    paths = {
        "--datasets": "datasets",
        "--config": "evals/configs/baseline.json",
        "--gate-config": "evals/configs/gate.json",
        "--agent-config": "evals/configs/agent.json",
        "--llm-root": "evals/llm",
        "--agent-root": "evals/llm-agent",
    }
    known = [part for option, path in paths.items() for part in (option, str(ROOT / path))]
    return cli.main(["gate", "--offline", *known, *args])


def test_a_higher_minimum_fails_the_same_answers(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = json.loads((ROOT / "evals/configs/gate.json").read_text(encoding="utf-8"))
    config["dev"]["mappings"]["min_hits"] = 229  # more than there are
    changed = tmp_path / "gate.json"
    changed.write_text(json.dumps(config), encoding="utf-8")
    assert _gate("--gate-config", str(changed)) == 1
    assert "FAIL dev: QUALITY DROPPED: mappings" in capsys.readouterr().out


def test_a_worse_prompt_fails_for_its_quality(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Real answers of the model to a prompt worsened on purpose (ADR 0008)."""
    answers = ROOT / "evals/worse-prompt"
    worse = (answers / "prompt.txt").read_text(encoding="utf-8")
    monkeypatch.setattr("structa_core.agent_prompt.SYSTEM_PROMPT", worse)
    monkeypatch.setattr("structa_evals.cli.PROMPT_VERSION", "3")
    monkeypatch.setattr("structa_agent.cli.PROMPT_VERSION", "3")
    roots = ["--llm-root", str(answers / "llm"), "--agent-root", str(answers / "agent")]
    assert _gate(*roots) == 1
    out = capsys.readouterr().out
    assert "FAIL dev: QUALITY DROPPED: mappings 135/228" in out
    assert "FAIL agent-with-memory: QUALITY DROPPED: mappings 96/162" in out


def test_a_changed_prompt_without_answers_fails_as_missing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("structa_core.agent_prompt.SYSTEM_PROMPT", "Map the columns.")
    assert _gate() == 1
    out = capsys.readouterr().out
    assert out.count("NO ANSWERS") == 2 and "QUALITY DROPPED" not in out
