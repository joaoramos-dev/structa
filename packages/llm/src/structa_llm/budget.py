"""Spend caps enforced in code: per run and for the whole phase (ADR 0006).

Every paid call is appended to a ledger (JSON lines). The phase cap counts the ledger, so
it holds across runs and machines that share the repository.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path


class BudgetExceededError(RuntimeError):
    """A call could take spending past a cap; it was not sent."""


class Budget:
    def __init__(self, *, run_limit_usd: float, phase_limit_usd: float, ledger: Path) -> None:
        self.run_limit_usd = run_limit_usd
        self.phase_limit_usd = phase_limit_usd
        self.ledger = ledger
        self.run_spent_usd = 0.0
        self.phase_spent_usd = self._read_ledger()

    def _read_ledger(self) -> float:
        if not self.ledger.exists():
            return 0.0
        lines = self.ledger.read_text(encoding="utf-8").splitlines()
        return round(sum(float(json.loads(line)["usd"]) for line in lines if line.strip()), 6)

    def check(self, worst_case_usd: float) -> None:
        if self.run_spent_usd + worst_case_usd > self.run_limit_usd:
            raise BudgetExceededError(
                f"run cap: spent {self.run_spent_usd:.4f} + up to {worst_case_usd:.4f}"
                f" > {self.run_limit_usd:.2f} USD"
            )
        if self.phase_spent_usd + worst_case_usd > self.phase_limit_usd:
            raise BudgetExceededError(
                f"phase cap: spent {self.phase_spent_usd:.4f} + up to {worst_case_usd:.4f}"
                f" > {self.phase_limit_usd:.2f} USD"
            )

    def charge(self, usd: float, label: str) -> None:
        self.run_spent_usd = round(self.run_spent_usd + usd, 6)
        self.phase_spent_usd = round(self.phase_spent_usd + usd, 6)
        self.ledger.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "usd": round(usd, 6),
            "label": label,
        }
        with self.ledger.open("ab") as handle:
            handle.write((json.dumps(entry) + "\n").encode("utf-8"))
