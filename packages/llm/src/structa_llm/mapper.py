"""One mapping call: request in, validated proposals out. Evaluation and agent share it."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from structa_core.agent_prompt import render_agent_message, system_prompt
from structa_core.alerts import Alert
from structa_core.interpret import interpret
from structa_core.memory import Recalled
from structa_core.prediction import ProposedMapping
from structa_core.prompt import MappingRequest
from structa_core.schema import ColumnRef
from structa_llm.client import Completion, MappingClient


@dataclass(frozen=True)
class MapperAnswer:
    mappings: tuple[ProposedMapping, ...]
    unmatched: dict[ColumnRef, float]
    issues: tuple[str, ...]
    completion: Completion


def ask_mapping(
    client: MappingClient,
    request: MappingRequest,
    label: str,
    *,
    recalled: Sequence[Recalled] = (),
    problems: Sequence[Alert] = (),
    current: Sequence[ProposedMapping] = (),
) -> MapperAnswer:
    completion = client.complete(
        system_prompt(memory=bool(recalled), problems=bool(problems)),
        render_agent_message(request, recalled, problems, current),
        label=label,
    )
    if completion.answer is None:
        issue = f"no usable answer ({completion.problem}); all no match"
        unmatched = dict.fromkeys(request.source_ids.values(), 0.0)
        return MapperAnswer((), unmatched, (issue,), completion)
    result = interpret(completion.answer, request)
    return MapperAnswer(result.mappings, result.unmatched, result.issues, completion)
