"""The agent as a graph: propose, verify, pause, simulate, correct, deliver (ADR 0007).

Three rules shape it:

- A resumed node runs again from its start. So the pause has a node of its own, with no
  model call and no write in it.
- The state holds names, codes and decisions as plain JSON, never rows of data.
- Only what a person approved is simulated, delivered or remembered.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, TypedDict

import psycopg
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

from structa_agent.inputs import Inputs, load_inputs
from structa_agent.report import render_agent_report
from structa_agent.review import (
    ReviewedMapping,
    ReviewError,
    apply_review,
    constants_of,
    dump_mapping,
    parse_review,
)
from structa_agent.store import MemoryStore
from structa_core.alerts import Alert, AlertCode, check_mappings
from structa_core.assemble import Assembly, assemble
from structa_core.etl_sql import RejectCode, generate, render_script
from structa_core.interpret import check_against_samples
from structa_core.memory import Recalled, recall, remember
from structa_core.prediction import ProposedMapping
from structa_core.prompt import MappingRequest, build_request
from structa_core.schema import ColumnRef
from structa_llm.client import MappingClient
from structa_llm.mapper import MapperAnswer, ask_mapping
from structa_llm.trace import Facts, NoTrace, Trace
from structa_migrate.report import rejects_csv
from structa_migrate.runner import MigrationError, Outcome, migrate

MAX_CORRECTIONS = 2


class AgentState(TypedDict, total=False):
    thread: str
    cap: float
    trace: str | None
    folder: str
    out: str
    inputs: str
    use_memory: bool
    settings: dict[str, Any]
    constants: dict[str, str]
    mappings: list[dict[str, Any]]
    changed: list[str]
    corrected: list[str]
    accepted: list[str]
    issues: list[str]
    left_out: list[str]
    alerts: list[dict[str, Any]]
    problems: list[dict[str, Any]]
    recalled: int
    round: int
    digest: str
    error: str | None
    reviewer: str
    remember: bool
    history: list[dict[str, Any]]
    status: str
    remembered: int


@dataclass(frozen=True)
class Tools:
    client: MappingClient
    memory: MemoryStore
    connect: Callable[[], psycopg.Connection]
    trace: Trace = field(default_factory=NoTrace)


class InputsChangedError(RuntimeError):
    """The files are not the ones the proposal was made from."""


def _inputs(state: AgentState) -> Inputs:
    inputs = load_inputs(Path(state["folder"]))
    if inputs.digest != state["inputs"]:
        raise InputsChangedError("the files in the folder changed; start a new thread")
    return inputs


def parse_mappings(items: Sequence[dict[str, Any]]) -> tuple[ProposedMapping, ...]:
    return tuple(ProposedMapping(**dict(ReviewedMapping.model_validate(item))) for item in items)


def _alerts(items: Sequence[dict[str, Any]]) -> tuple[Alert, ...]:
    return tuple(Alert.model_validate(item) for item in items)


def _dump_alert(alert: Alert) -> dict[str, Any]:
    return alert.model_dump(mode="json") | {"target": str(alert.target)}


def _assembly(state: AgentState, inputs: Inputs) -> Assembly:
    constants = constants_of(state["constants"], inputs.target)
    return assemble(parse_mappings(state["mappings"]), constants, inputs.source, inputs.target)


def _check(state: AgentState, inputs: Inputs) -> tuple[Alert, ...]:
    mappings = parse_mappings(state["mappings"])
    filled = {m.target for m in mappings} | set(constants_of(state["constants"], inputs.target))
    return check_mappings(
        mappings,
        filled,
        inputs.source,
        inputs.source_rows,
        inputs.target,
        inputs.target_rows,
    )


def _digest(state: AgentState) -> str:
    """Everything the reviewer sees and approves."""
    seen = {
        key: state.get(key)
        for key in ("inputs", "round", "mappings", "constants", "alerts", "left_out", "accepted")
    }
    return hashlib.sha256(json.dumps(seen, sort_keys=True).encode()).hexdigest()


def recall_for(tools_memory: MemoryStore, inputs: Inputs) -> tuple[Recalled, ...]:
    return recall(tools_memory.entries(), inputs.source, inputs.source_rows, inputs.target)


def proposal_request(inputs: Inputs) -> MappingRequest:
    """Every table in one call, the mode ADR 0006 measured as best."""
    return build_request(
        [(t, inputs.source_rows[t.name]) for t in inputs.source.tables],
        tuple(inputs.target.column_refs()),
        inputs.target,
        inputs.target_rows,
    )


def propose_mappings(
    client: MappingClient, inputs: Inputs, recalled: Sequence[Recalled], label: str
) -> tuple[tuple[ProposedMapping, ...], MapperAnswer, tuple[str, ...]]:
    answer = ask_mapping(client, proposal_request(inputs), label, recalled=recalled)
    checked, issues = check_against_samples(answer.mappings, inputs.source_rows, inputs.target)
    return checked, answer, (*answer.issues, *issues)


def correct_mappings(
    client: MappingClient,
    inputs: Inputs,
    mappings: Sequence[ProposedMapping],
    problems: Sequence[Alert],
    recalled: Sequence[Recalled],
    label: str,
) -> tuple[dict[ColumnRef, ProposedMapping], tuple[str, ...]]:
    """Ask again about the target columns with problems only, with the tables involved."""
    targets = tuple(dict.fromkeys(p.target for p in problems))
    target_tables = {t.table for t in targets}
    tables = {s.table for m in mappings if m.target.table in target_tables for s in m.sources}
    # A target table nothing fills yet could come from anywhere.
    if any(all(m.target.table != name for m in mappings) for name in target_tables):
        tables = {t.name for t in inputs.source.tables}
    request = build_request(
        [(t, inputs.source_rows[t.name]) for t in inputs.source.tables if t.name in tables],
        targets,
        inputs.target,
        inputs.target_rows,
    )
    answer = ask_mapping(
        client, request, label, recalled=recalled, problems=problems, current=mappings
    )
    checked, issues = check_against_samples(answer.mappings, inputs.source_rows, inputs.target)
    return {m.target: m for m in checked}, (*answer.issues, *issues)


def _rejected(outcome: Outcome, known: Sequence[Alert]) -> list[Alert]:
    """Rejects no other alert explains. A row lost with its parent is not a cause."""
    explained = {a.target for a in known}
    counts: dict[tuple[ColumnRef, str], int] = {}
    for item in outcome.rejects:
        ref = ColumnRef(table=item.target_table, column=item.target_column)
        if ref not in explained and item.code != RejectCode.PARENT_REJECTED:
            counts[ref, item.code] = counts.get((ref, item.code), 0) + 1
    return [
        Alert(target=ref, code=AlertCode.REJECTED, count=count, detail=code)
        for (ref, code), count in counts.items()
    ]


def _facts(update: AgentState) -> Facts:
    """Numbers only: how many of each thing a step produced."""
    facts: Facts = {}
    for key in ("mappings", "changed", "issues", "left_out", "alerts", "problems"):
        value = update.get(key)
        if isinstance(value, list):
            facts[key] = len(value)
    for key in ("round", "recalled", "remembered"):
        number = update.get(key)
        if isinstance(number, int):
            facts[key] = number
    return facts


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def build_graph(
    tools: Tools, checkpointer: BaseCheckpointSaver[Any]
) -> CompiledStateGraph[AgentState, None, AgentState, AgentState]:
    def recalled_for(state: AgentState, inputs: Inputs) -> tuple[Recalled, ...]:
        return recall_for(tools.memory, inputs) if state["use_memory"] else ()

    def simulate_spec(state: AgentState, inputs: Inputs) -> tuple[Assembly, Outcome]:
        assembly = _assembly(state, inputs)
        if assembly.spec is None:
            raise MigrationError("; ".join(assembly.left_out))
        with tools.connect() as connection:
            outcome = migrate(
                connection, assembly.spec, inputs.source, inputs.target, inputs.raw, commit=False
            )
        return assembly, outcome

    def propose(state: AgentState) -> AgentState:
        inputs = _inputs(state)
        recalled = recalled_for(state, inputs)
        label = f"agent/{inputs.source.system}/propose"
        mappings, _, issues = propose_mappings(tools.client, inputs, recalled, label)
        return {
            "mappings": [dump_mapping(m) for m in mappings],
            "issues": list(issues),
            "recalled": len(recalled),
        }

    def verify(state: AgentState) -> AgentState:
        inputs = _inputs(state)
        update: AgentState = {
            "left_out": list(_assembly(state, inputs).left_out),
            "alerts": [_dump_alert(a) for a in _check(state, inputs)],
        }
        merged: AgentState = {**state, **update}
        return {**update, "digest": _digest(merged)}

    def review(state: AgentState) -> AgentState:
        # Runs again from here on resume: nothing before the pause may have an effect.
        text = interrupt({"proposal": state["digest"], "round": state["round"]})
        inputs = _inputs(state)
        try:
            answer = parse_review(text)
            if answer.decision == "pending":
                raise ReviewError("decision is still pending")
            if answer.decision == "reject":
                if answer.proposal != state["digest"]:
                    raise ReviewError("this review was made for another proposal; run show again")
                return {"status": "rejected", "error": None, "reviewer": answer.reviewer}
            approved = apply_review(
                answer,
                state["digest"],
                parse_mappings(state["mappings"]),
                inputs.source,
                inputs.target,
            )
        except ReviewError as exc:
            return {"error": str(exc)}
        targets = {str(m.target) for m in approved.mappings}
        corrected = (set(state["corrected"]) | set(approved.corrected)) & targets
        entry = {
            "round": state["round"],
            "proposal": state["digest"],
            "reviewer": answer.reviewer,
            "corrected": list(approved.corrected),
            "accepted": list(approved.accepted),
        }
        return {
            "mappings": [dump_mapping(m) for m in approved.mappings],
            "constants": approved.constants,
            "accepted": list(approved.accepted),
            "corrected": sorted(corrected),
            "reviewer": answer.reviewer,
            "remember": answer.remember,
            "history": [*state["history"], entry],
            "status": "approved",
            "error": None,
        }

    def simulate(state: AgentState) -> AgentState:
        inputs = _inputs(state)
        try:
            _, outcome = simulate_spec(state, inputs)
        except MigrationError as exc:
            return {"error": f"simulation failed: {exc}", "changed": [], "status": "waiting"}
        alerts = _check(state, inputs)
        found = [*alerts, *_rejected(outcome, alerts)]
        problems = [a for a in found if str(a.target) not in state["accepted"]]
        return {"problems": [_dump_alert(a) for a in problems]}

    def correct(state: AgentState) -> AgentState:
        inputs = _inputs(state)
        mappings = parse_mappings(state["mappings"])
        number = state["round"] + 1
        fixed, issues = correct_mappings(
            tools.client,
            inputs,
            mappings,
            _alerts(state["problems"]),
            recalled_for(state, inputs),
            f"agent/{inputs.source.system}/correct-{number}",
        )
        merged = {m.target: m for m in mappings} | fixed
        return {
            "mappings": [dump_mapping(m) for m in merged.values()],
            "changed": sorted(str(t) for t in fixed),
            "issues": list(issues),
            "round": number,
            "status": "waiting",
        }

    def deliver(state: AgentState) -> AgentState:
        # Simulated again instead of keeping rejects, which carry keys of rows, in the state.
        inputs = _inputs(state)
        assembly, outcome = simulate_spec(state, inputs)
        if assembly.spec is None:  # simulate_spec already refused it
            raise MigrationError("no specification")
        out = Path(state["out"])
        sql = generate(assembly.spec, inputs.source, inputs.target)
        _write(out / "spec.yaml", assembly.spec.to_yaml())
        _write(out / "migration.sql", render_script(sql, assembly.spec))
        _write(out / "rejects.csv", rejects_csv(outcome))
        report = render_agent_report(
            assembly, outcome, _alerts(state["problems"]), state["history"], state["round"]
        )
        _write(out / "report.md", report)
        return {"status": "delivered_with_problems" if state["problems"] else "delivered"}

    def memorize(state: AgentState) -> AgentState:
        if not state["remember"]:
            return {"remembered": 0}
        inputs = _inputs(state)
        broken = {str(p.target) for p in _alerts(state["problems"])}
        entries = [
            entry
            for mapping in parse_mappings(state["mappings"])
            if str(mapping.target) not in broken
            and (
                entry := remember(
                    mapping,
                    inputs.source,
                    inputs.source_rows,
                    inputs.target,
                    corrected=str(mapping.target) in state["corrected"],
                )
            )
        ]
        tools.memory.save(entries, approved_by=state["reviewer"], thread=state["thread"])
        return {"remembered": len(entries)}

    def after_review(state: AgentState) -> Literal["review", "simulate", "__end__"]:
        if state.get("error"):
            return "review"
        return "__end__" if state["status"] == "rejected" else "simulate"

    def after_simulate(state: AgentState) -> Literal["verify", "correct", "deliver"]:
        if state.get("error"):
            return "verify"
        if state["problems"] and state["round"] < MAX_CORRECTIONS:
            return "correct"
        return "deliver"

    def traced(name: str, node: Callable[[AgentState], AgentState]) -> Any:
        def run(state: AgentState) -> AgentState:
            with tools.trace.step(name) as facts:
                update = node(state)
                facts.update(_facts(update))
            return update

        return run

    graph = StateGraph(AgentState)
    graph.add_node("propose", traced("propose", propose))
    graph.add_node("verify", traced("verify", verify))
    # Not traced: the pause ends in an exception of the library, and a wait is not work.
    graph.add_node("review", review)
    graph.add_node("simulate", traced("simulate", simulate))
    graph.add_node("correct", traced("correct", correct))
    graph.add_node("deliver", traced("deliver", deliver))
    graph.add_node("memorize", traced("memorize", memorize))
    graph.add_edge(START, "propose")
    graph.add_edge("propose", "verify")
    graph.add_edge("verify", "review")
    graph.add_conditional_edges("review", after_review)
    graph.add_conditional_edges("simulate", after_simulate)
    graph.add_edge("correct", "verify")
    graph.add_edge("deliver", "memorize")
    graph.add_edge("memorize", END)
    return graph.compile(checkpointer=checkpointer)
