import json
from pathlib import Path

import pytest

from structa_core.gold import DatasetSplit, GoldStandard
from structa_core.prediction import PredictionSet
from structa_evals.cli import main
from structa_evals.metrics import Proportion
from structa_evals.report import build_report, format_proportion, render_markdown

DATASETS = Path(__file__).resolve().parents[2] / "datasets"


def test_format_proportion_uses_decimal_comma() -> None:
    assert format_proportion(Proportion(2, 3)) == "66,7% [20,8-93,9] 2/3"
    assert format_proportion(Proportion(0, 0)) == "n/d 0/0"


def test_dev_report_lists_the_most_confident_errors(
    gold: GoldStandard, sample: PredictionSet
) -> None:
    report = build_report(sample, gold, accept_threshold=0.75)
    assert report["columns"] == 4
    assert report["overall"]["accuracy"]["hits"] == 3
    assert report["cost"] == {"llm_calls": 0, "usd": 0.0}
    assert [e["source"] for e in report["errors"]] == ["S.b"]
    assert report["errors"][0]["gold"] == ["T.y"]


def test_test_report_lists_no_errors(gold: GoldStandard, sample: PredictionSet) -> None:
    test_gold = gold.model_copy(update={"split": DatasetSplit.TEST})
    predictions = sample.model_copy(update={"split": DatasetSplit.TEST})
    assert build_report(predictions, test_gold, accept_threshold=0.75)["errors"] == []


def test_markdown_has_one_column_per_split(gold: GoldStandard, sample: PredictionSet) -> None:
    dev = build_report(sample, gold, accept_threshold=0.75)
    text = render_markdown([dev])
    assert "| Métrica | dev |" in text
    assert "Acerto da decisão" in text
    assert "`S.b`" in text


def test_cli_refuses_to_run_without_a_calibration(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="calibrate"):
        main(["baseline", "--datasets", str(DATASETS), "--config", str(tmp_path / "none.json")])


def test_cli_writes_identical_reports_twice(tmp_path: Path) -> None:
    config = tmp_path / "baseline.json"
    assert main(["calibrate", "--datasets", str(DATASETS), "--config", str(config)]) == 0
    calibration = json.loads(config.read_text(encoding="utf-8"))
    assert calibration["pairs"] == ["loja_a__plataforma_x"]

    def run(out: Path) -> dict[str, bytes]:
        args = ["baseline", "--datasets", str(DATASETS), "--config", str(config)]
        assert main([*args, "--out", str(out)]) == 0
        return {p.name: p.read_bytes() for p in sorted(out.iterdir())}

    first, second = run(tmp_path / "a"), run(tmp_path / "b")
    assert first == second
    assert set(first) == {
        "README.md",
        "dev.json",
        "dev.predictions.json",
        "test.json",
        "test.predictions.json",
    }
    assert all(b"\r\n" not in content for content in first.values())
