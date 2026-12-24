"""Start, look at and resume a migration. State lives in PostgreSQL between processes."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any

import langsmith
import psycopg
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StateSnapshot
from psycopg.rows import DictRow

from structa_agent.graph import AgentState, Tools, build_graph
from structa_agent.inputs import load_inputs
from structa_agent.review import constants_of, parse_review
from structa_agent.store import checkpointer, only_one
from structa_llm.client import CallSettings

DEFAULT_CAP_USD = 1.0  # per migration, over every process that works on it


class SessionError(RuntimeError):
    """The thread cannot do what was asked."""


class Session:
    def __init__(self, connection: psycopg.Connection[DictRow], tools: Tools, thread: str) -> None:
        # LangGraph writes checkpoints from other threads, through this connection, while the
        # nodes run. A query of ours on it at that moment breaks both.
        if tools.memory.connection is connection:
            raise ValueError("the memory needs a connection of its own")
        self.lock_connection = tools.memory.connection
        self.thread = thread
        self.graph = build_graph(tools, checkpointer(connection))
        self.config: RunnableConfig = {"configurable": {"thread_id": thread}}

    def snapshot(self) -> StateSnapshot:
        return self.graph.get_state(self.config)

    def state(self) -> dict[str, Any]:
        values: dict[str, Any] = self.snapshot().values
        if not values:
            raise SessionError(f"{self.thread}: no such thread")
        return values

    def waiting(self) -> bool:
        """Paused for a person, as opposed to finished or stopped by an error."""
        return bool(self.snapshot().interrupts)

    def _run(self, value: AgentState | Command[Any] | None) -> dict[str, Any]:
        # The state describes a client's schema: never sent to a tracing service, even when
        # the machine has LangSmith configured for something else.
        with langsmith.tracing_context(enabled=False):
            self.graph.invoke(value, self.config, durability="sync")
        return self.state()

    def start(
        self,
        folder: Path,
        out: Path,
        settings: CallSettings,
        *,
        constants: Mapping[str, str],
        use_memory: bool,
        cap: float = DEFAULT_CAP_USD,
        trace: str | None = None,
    ) -> dict[str, Any]:
        inputs = load_inputs(folder)
        constants_of(constants, inputs.target)
        with only_one(self.lock_connection, self.thread):
            if self.snapshot().values:
                raise SessionError(f"{self.thread}: already exists; choose another name")
            return self._run(
                {
                    "thread": self.thread,
                    "cap": cap,
                    "trace": trace,
                    "folder": str(folder.resolve()),
                    "out": str(out.resolve()),
                    "inputs": inputs.digest,
                    "use_memory": use_memory,
                    "settings": asdict(settings),
                    "constants": dict(constants),
                    "mappings": [],
                    "changed": [],
                    "corrected": [],
                    "accepted": [],
                    "issues": [],
                    "problems": [],
                    "history": [],
                    "round": 0,
                    "error": None,
                    "remember": False,
                    "status": "waiting",
                }
            )

    def resume(self, review: str | None) -> dict[str, Any]:
        """Hand in a review, or continue a run an error stopped (without a review)."""
        with only_one(self.lock_connection, self.thread):
            snapshot = self.snapshot()
            if not snapshot.values:
                raise SessionError(f"{self.thread}: no such thread")
            if not snapshot.next:
                raise SessionError(f"{self.thread}: already finished")
            if review is None:
                if snapshot.interrupts:
                    raise SessionError(f"{self.thread}: waiting for a review")
                return self._run(None)
            if not snapshot.interrupts:
                raise SessionError(
                    f"{self.thread}: stopped before the review; resume without --review first"
                )
            # Checked before it reaches the graph, so a half-edited file costs nothing.
            if parse_review(review).decision == "pending":
                raise SessionError("decision is still pending in the review file")
            return self._run(Command(resume=review))
