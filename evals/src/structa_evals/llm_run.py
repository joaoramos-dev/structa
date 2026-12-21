"""LLM mappers: the per-table pipeline and the single-prompt comparison (ADR 0005).

pipeline  profile -> mask -> candidate search -> one call per source table -> validate
single    one call with every source table and every target column (comparison only)
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from structa_core.baseline import BaselineParams, score_pairs
from structa_core.candidates import CandidateParams, candidate_targets
from structa_core.interpret import check_against_samples, interpret, to_predictions
from structa_core.prediction import PredictionSet, ProposedMapping
from structa_core.prompt import PROMPT_VERSION, SYSTEM_PROMPT, build_request, render_user_message
from structa_core.schema import ColumnRef, Table
from structa_datagen.dataset import LoadedPair
from structa_llm.client import Completion, MappingClient

System = Literal["pipeline", "single"]

# Chosen on dev: the smallest offer with every gold target of dev covered (ADR 0005).
DEV_OFFER = CandidateParams(tables=2, columns=3)


@dataclass
class CallLog:
    calls: int = 0
    cached: int = 0
    usd: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    issues: list[str] = field(default_factory=list)

    def record(self, completion: Completion) -> None:
        self.calls += 1
        self.cached += int(completion.cached)
        self.usd = round(self.usd + completion.cost_usd, 6)
        self.input_tokens += sum(
            u.input_tokens + u.cache_creation_input_tokens + u.cache_read_input_tokens
            for u in completion.usage
        )
        self.output_tokens += sum(u.output_tokens for u in completion.usage)
        self.latency_s = round(self.latency_s + completion.latency_s, 3)

    def to_dict(self) -> dict[str, object]:
        return {
            "llm_calls": self.calls,
            "usd": self.usd,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "latency_s": self.latency_s,
        }


@dataclass(frozen=True)
class LlmResult:
    predictions: PredictionSet
    log: CallLog
    offered: dict[str, tuple[ColumnRef, ...]]


def _call(
    client: MappingClient,
    loaded: LoadedPair,
    tables: Sequence[Table],
    targets: Sequence[ColumnRef],
    label: str,
    log: CallLog,
) -> tuple[list[ProposedMapping], dict[ColumnRef, float]]:
    request = build_request(
        [(t, loaded.source_rows.get(t.name, [])) for t in tables],
        targets,
        loaded.target,
        loaded.target_rows,
    )
    completion = client.complete(SYSTEM_PROMPT, render_user_message(request), label=label)
    log.record(completion)
    if completion.answer is None:
        log.issues.append(f"{label}: no usable answer ({completion.problem}); all no match")
        return [], dict.fromkeys(request.source_ids.values(), 0.0)
    result = interpret(completion.answer, request)
    log.issues.extend(f"{label}: {issue}" for issue in result.issues)
    return list(result.mappings), result.unmatched


def run_llm(
    system: System,
    loaded: LoadedPair,
    client: MappingClient,
    baseline: BaselineParams,
    offer: CandidateParams,
) -> LlmResult:
    gold = loaded.gold
    log = CallLog()
    all_targets = tuple(loaded.target.column_refs())
    mappings: list[ProposedMapping] = []
    unmatched: dict[ColumnRef, float] = {}
    if system == "pipeline":
        offered = candidate_targets(score_pairs(loaded.source, loaded.target), baseline, offer)
        for table in loaded.source.tables:
            label = f"{gold.split.value}/{gold.pair}/pipeline/{table.name}"
            found, rest = _call(client, loaded, [table], offered[table.name], label, log)
            mappings += found
            unmatched.update(rest)
    else:
        offered = {t.name: all_targets for t in loaded.source.tables}
        label = f"{gold.split.value}/{gold.pair}/single"
        mappings, unmatched = _call(client, loaded, loaded.source.tables, all_targets, label, log)

    # A target proposed from two tables (pipeline) keeps the most confident proposal.
    best: dict[ColumnRef, ProposedMapping] = {}
    for mapping in mappings:
        current = best.get(mapping.target)
        if current is not None:
            log.issues.append(f"{mapping.target}: proposed by two tables; kept the most confident")
            if current.confidence >= mapping.confidence:
                for source in mapping.sources:
                    unmatched.setdefault(source, 0.0)
                continue
            for source in current.sources:
                unmatched.setdefault(source, 0.0)
        best[mapping.target] = mapping
    checked, issues = check_against_samples(list(best.values()), loaded.source_rows, loaded.target)
    log.issues.extend(issues)

    sources = list(loaded.source.column_refs())
    linked = {s for m in checked for s in m.sources}
    unmatched = {s: c for s, c in unmatched.items() if s not in linked}
    settings = client.settings
    params: dict[str, float | int | str | bool] = {
        "model": settings.model,
        "effort": settings.effort,
        "prompt_version": PROMPT_VERSION,
    }
    if system == "pipeline":
        params |= {"candidate_tables": offer.tables, "candidate_columns": offer.columns}
    predictions = PredictionSet(
        pair=gold.pair,
        split=gold.split,
        system=f"llm-{system}",
        version=PROMPT_VERSION,
        params=params,
        predictions=to_predictions(checked, unmatched, sources),
        mappings=checked,
    )
    return LlmResult(predictions=predictions, log=log, offered=offered)
