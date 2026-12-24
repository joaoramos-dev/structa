from pathlib import Path

import pytest

from structa_llm.budget import Budget, BudgetExceededError, FileLedger


def test_refuses_a_call_that_could_pass_the_run_cap(tmp_path: Path) -> None:
    budget = Budget(
        run_limit_usd=1.0, total_limit_usd=10.0, ledger=FileLedger(tmp_path / "ledger.jsonl")
    )
    budget.reserve(0.6, "next")
    budget.settle(0, 0.6, "call 1")
    with pytest.raises(BudgetExceededError, match="run"):
        budget.reserve(0.5, "next")


def test_the_total_cap_counts_earlier_runs_from_the_ledger(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.jsonl"
    first = Budget(run_limit_usd=5.0, total_limit_usd=2.0, ledger=FileLedger(ledger))
    first.settle(0, 1.5, "earlier run")
    second = Budget(run_limit_usd=5.0, total_limit_usd=2.0, ledger=FileLedger(ledger))
    assert second.total_spent_usd == pytest.approx(1.5)
    assert second.run_spent_usd == 0.0
    with pytest.raises(BudgetExceededError, match="total"):
        second.reserve(0.6, "next")


def test_a_missing_ledger_means_nothing_spent(tmp_path: Path) -> None:
    budget = Budget(
        run_limit_usd=1.0, total_limit_usd=1.0, ledger=FileLedger(tmp_path / "none.jsonl")
    )
    assert budget.total_spent_usd == 0.0
