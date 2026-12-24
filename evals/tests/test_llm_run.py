import json
import re
from pathlib import Path

import pytest

from structa_core.baseline import BaselineParams
from structa_datagen.dataset import LoadedPair, load_pair
from structa_datagen.pairs import PAIRS
from structa_evals.llm_run import DEV_OFFER, run_llm
from structa_evals.metrics import outcomes
from structa_llm.budget import Budget, FileLedger
from structa_llm.cache import ResponseCache
from structa_llm.client import CallSettings, MappingClient, RawResult
from structa_llm.pricing import TokenUsage

DATASETS = Path(__file__).resolve().parents[2] / "datasets"
PARAMS = BaselineParams(column_weight=0.6, table_weight=0.4, type_weight=0.0, threshold=0.58)


class FirstColumnSender:
    """Maps the first source column to the first target with identity; nothing else."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, *, system: str, user: str, settings: CallSettings) -> RawResult:
        self.calls += 1
        match = re.search(r"<schema_data>\n(.*)\n</schema_data>", user, re.DOTALL)
        assert match is not None
        payload = json.loads(match.group(1))
        step = {
            "kind": "identity",
            "to": "",
            "factor": "",
            "ndigits": 0,
            "mapping": [],
            "format": "",
            "output": "",
            "separator": "",
            "index": 0,
        }
        answer = {
            "mappings": [
                {
                    "target": payload["target_columns"][0]["id"],
                    "sources": [payload["source_columns"][0]["id"]],
                    "steps": [step],
                    "confidence": 0.9,
                    "evidence": "first with first",
                }
            ],
            "unmatched": [],
        }
        return RawResult(
            text=json.dumps(answer),
            stop_reason="stop",
            served_by=settings.model,
            usage=TokenUsage(2000, 500),
            latency_s=0.5,
        )


@pytest.fixture(scope="module")
def dev() -> LoadedPair:
    return load_pair(DATASETS, next(p for p in PAIRS if p.split == "dev"))


def client(tmp_path: Path, sender: FirstColumnSender) -> MappingClient:
    return MappingClient(
        sender=sender,
        cache=ResponseCache(tmp_path / "cache"),
        budget=Budget(
            run_limit_usd=3.0, total_limit_usd=30.0, ledger=FileLedger(tmp_path / "l.jsonl")
        ),
        settings=CallSettings(max_tokens=1000),
        prompt_version="test",
    )


def test_pipeline_calls_once_per_source_table_then_reads_the_cache(
    tmp_path: Path, dev: LoadedPair
) -> None:
    sender = FirstColumnSender()
    result = run_llm("pipeline", dev, client(tmp_path, sender), PARAMS, DEV_OFFER)
    assert sender.calls == len(dev.source.tables) == result.log.calls
    assert result.log.usd > 0
    # Every source is predicted, so the run can be measured against the gold standard.
    assert len(outcomes(result.predictions, dev.gold, 0.9)) == len(dev.gold.targets_by_source())
    assert result.predictions.mappings
    assert any("omitted" in issue for issue in result.log.issues)

    again = run_llm("pipeline", dev, client(tmp_path, sender), PARAMS, DEV_OFFER)
    assert sender.calls == len(dev.source.tables)
    assert again.log.cached == again.log.calls
    assert again.predictions == result.predictions


def test_single_prompt_is_one_call_over_every_target(tmp_path: Path, dev: LoadedPair) -> None:
    sender = FirstColumnSender()
    result = run_llm("single", dev, client(tmp_path, sender), PARAMS, DEV_OFFER)
    assert sender.calls == 1
    total = sum(len(t.columns) for t in dev.target.tables)
    assert all(len(refs) == total for refs in result.offered.values())
