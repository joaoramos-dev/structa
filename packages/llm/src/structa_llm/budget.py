"""Spend caps enforced in code: per run and in total, over a ledger (ADR 0006, ADR 0008).

The most a call can cost is reserved before it is sent and corrected when the answer
arrives. A process that dies in between leaves the reservation, where the ledger keeps
one: the call may have been paid, so the total errs on the high side.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol


class BudgetExceededError(RuntimeError):
    """A call could take spending past a cap; it was not sent."""


class Ledger(Protocol):
    def spent(self) -> float: ...
    def reserve(self, usd: float, label: str) -> int: ...
    def settle(self, entry: int, usd: float, label: str) -> None: ...


class FileLedger:
    """One JSON line per paid call, committed with the evaluation's cached answers.

    Reservations are not written: a line in the repository is always a real cost.
    """

    def __init__(self, path: Path) -> None:
        self.path = path

    def spent(self) -> float:
        if not self.path.exists():
            return 0.0
        lines = self.path.read_text(encoding="utf-8").splitlines()
        return round(sum(float(json.loads(line)["usd"]) for line in lines if line.strip()), 6)

    def reserve(self, usd: float, label: str) -> int:
        return 0

    def settle(self, entry: int, usd: float, label: str) -> None:
        if usd == 0:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = {
            "at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "usd": round(usd, 6),
            "label": label,
        }
        with self.path.open("ab") as handle:
            handle.write((json.dumps(line) + "\n").encode("utf-8"))


class Budget:
    def __init__(self, *, run_limit_usd: float, total_limit_usd: float, ledger: Ledger) -> None:
        self.run_limit_usd = run_limit_usd
        self.total_limit_usd = total_limit_usd
        self.ledger = ledger
        self.run_spent_usd = 0.0

    @property
    def total_spent_usd(self) -> float:
        # Read every time: another process may have spent since this one started.
        return self.ledger.spent()

    def reserve(self, worst_case_usd: float, label: str) -> int:
        for name, spent, limit in (
            ("run", self.run_spent_usd, self.run_limit_usd),
            ("total", self.total_spent_usd, self.total_limit_usd),
        ):
            if spent + worst_case_usd > limit:
                raise BudgetExceededError(
                    f"{name} cap: spent {spent:.4f} + up to {worst_case_usd:.4f} > {limit:.2f} USD"
                )
        return self.ledger.reserve(worst_case_usd, label)

    def settle(self, entry: int, usd: float, label: str) -> None:
        self.run_spent_usd = round(self.run_spent_usd + usd, 6)
        self.ledger.settle(entry, usd, label)
