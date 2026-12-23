import json
from pathlib import Path
from typing import Any

from structa_core.prediction import PredictionSet
from structa_core.schema import ColumnRef
from structa_datagen.dataset import load_pair
from structa_datagen.pairs import PAIRS
from structa_evals.agent_run import (
    GROUPS,
    PLANTS,
    Run,
    _alerts,
    agent_settings,
    compare,
    gold_mappings,
    group_of,
    plant,
    teach,
)
from structa_evals.specs import right_targets

ROOT = Path(__file__).resolve().parents[2]
SCHOOL, EXAM = (load_pair(ROOT / "datasets", p) for p in PAIRS if p.split == "agent")
EMPTY = PredictionSet(
    pair="p", split=EXAM.gold.split, system="s", version="1", params={}, predictions=()
)


def run(*wrong: str) -> Run:
    groups = group_of(EXAM.gold)
    entry: dict[str, Any] = {
        "wrong": {g: [t for t in wrong if groups[ColumnRef.parse(t)] == g] for g in GROUPS}
    }
    right = frozenset(t for t in groups if str(t) not in wrong)
    return Run(predictions=EMPTY, right=right, entry=entry)


def test_the_frozen_configuration_matches_the_code() -> None:
    frozen = json.loads((ROOT / "evals/configs/agent.json").read_text(encoding="utf-8"))
    assert {k: frozen.get(k) for k in agent_settings()} == agent_settings()


def test_right_mappings_raise_no_alert_in_either_store() -> None:
    for pair in (SCHOOL, EXAM):
        assert _alerts(pair, gold_mappings(pair.gold)) == ()


def test_every_planted_error_is_an_error_and_alerts_point_only_at_them() -> None:
    broken = plant(SCHOOL.gold)
    right = right_targets(broken, SCHOOL.gold, SCHOOL.source_rows, SCHOOL.target)
    planted = {p.target for p in PLANTS}
    assert {str(m.target) for m in SCHOOL.gold.mappings} - {str(t) for t in right} == planted
    assert {str(a.target) for a in _alerts(SCHOOL, broken)} <= planted


def test_teaching_remembers_every_approved_mapping_and_marks_the_corrected() -> None:
    first = run("sales.status")
    memory = teach(SCHOOL, first)
    assert len(memory) == len(SCHOOL.gold.mappings)
    assert [str(e.target) for e in memory if e.corrected] == ["sales.status"]


def test_the_goal_needs_fewer_errors_and_no_new_one_on_swapped_codes() -> None:
    assert compare([run("sales.status", "goods.cost")], [run("goods.cost")])["goal_met"]
    assert not compare([run("goods.cost")], [run("goods.cost")])["goal_met"]
    traded = compare([run("sales.status", "goods.cost")], [run("members.active")])
    assert traded["lost_swapped"] == ["members.active"] and not traded["goal_met"]
    # Wrong without memory too, so the memory did not cause it.
    same = compare([run("members.active", "goods.cost")], [run("members.active")])
    assert same["goal_met"]
