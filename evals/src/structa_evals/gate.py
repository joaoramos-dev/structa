"""The quality gate: does the current prompt still map as well as the committed minimum? (ADR 0008)

It measures what the code does now, with the model and prompt in the code, on the dev pair and
on the agent pairs with memory. The test split is never loaded. Answers come from the committed
cache; without one, the gate fails and says so, which is a different failure from low quality.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

MEASURES = ("mappings", "decisions")


@dataclass(frozen=True)
class Score:
    """Hits over every repeat: right mappings, and right decisions per source column."""

    mappings: tuple[int, int]
    decisions: tuple[int, int]

    @classmethod
    def total(cls, scores: Sequence[Score]) -> Score:
        def add(measure: str) -> tuple[int, int]:
            pairs = [getattr(score, measure) for score in scores]
            return sum(p[0] for p in pairs), sum(p[1] for p in pairs)

        return cls(add("mappings"), add("decisions"))


@dataclass(frozen=True)
class Verdict:
    suite: str
    passed: bool
    text: str


def judge(suite: str, score: Score, minimum: Mapping[str, Any]) -> list[Verdict]:
    """``minimum`` holds, for each measure, the least hits accepted and the expected total."""
    verdicts = []
    for measure in MEASURES:
        hits, total = getattr(score, measure)
        least, expected = minimum[measure]["min_hits"], minimum[measure]["total"]
        if total != expected:
            text = f"{measure} measured over {total}, but the minimum was set over {expected}"
            verdicts.append(Verdict(suite, False, text))
            continue
        passed = hits >= least
        text = f"{measure} {hits}/{total}, minimum {least}"
        verdicts.append(Verdict(suite, passed, text if passed else f"QUALITY DROPPED: {text}"))
    return verdicts


def missing(suite: str, reason: str) -> Verdict:
    return Verdict(
        suite,
        False,
        f"NO ANSWERS for the current prompt and model ({reason}). Run `structa-eval gate` with "
        "a key and commit the new files under evals/",
    )


def render(verdicts: Sequence[Verdict]) -> str:
    lines = [f"{'ok  ' if v.passed else 'FAIL'} {v.suite}: {v.text}" for v in verdicts]
    lines.append("gate passed" if all(v.passed for v in verdicts) else "gate failed")
    return "\n".join(lines)
