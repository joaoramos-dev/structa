"""A small migration and a model that answers from a script. Run as a program, it dies
in the middle of its second model call."""

from __future__ import annotations

import csv
import json
import os
import re
import sys
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path
from typing import Any

import psycopg
import yaml

from structa_agent.cli import make_client
from structa_agent.graph import Tools
from structa_agent.session import Session
from structa_agent.store import MemoryStore, ThreadLedger, open_connection
from structa_core.schema import Column, ColumnType, Schema, Table
from structa_llm.budget import Budget
from structa_llm.client import CallSettings, RawResult, Sender
from structa_llm.pricing import TokenUsage
from structa_llm.trace import NoTrace, Trace

Step = dict[str, Any]
Link = tuple[str, str, list[Step]]  # target, source, steps

SOURCE = Table(
    name="MOV",
    primary_key=("COD",),
    columns=(
        Column(name="COD", type=ColumnType.INTEGER, nullable=False),
        Column(name="SIT", type=ColumnType.TEXT),
        Column(name="NOM", type=ColumnType.TEXT),
    ),
)
TARGET = Table(
    name="sales",
    primary_key=("id",),
    columns=(
        Column(name="id", type=ColumnType.INTEGER, nullable=False),
        Column(name="status", type=ColumnType.TEXT),
        Column(name="buyer", type=ColumnType.TEXT),
    ),
)
STATUS = {"1": "paid", "2": "sent"}


def codes(mapping: dict[str, str]) -> list[Step]:
    return [{"kind": "map_values", "mapping": mapping}]


ID: Link = ("sales.id", "MOV.COD", [])
BUYER: Link = ("sales.buyer", "MOV.NOM", [])
RIGHT: Link = ("sales.status", "MOV.SIT", codes(STATUS))
PARTIAL: Link = ("sales.status", "MOV.SIT", codes({"1": "paid"}))
EXCHANGED: Link = ("sales.status", "MOV.SIT", codes({"1": "sent", "2": "paid"}))


def write_folder(folder: Path, source_system: str, target_system: str) -> Path:
    def table(path: Path, header: list[str], rows: list[list[str]]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as file:
            csv.writer(file, lineterminator="\n").writerows([header, *rows])

    schemas = {
        "source": Schema(system=source_system, tables=(SOURCE,)),
        "target": Schema(system=target_system, tables=(TARGET,)),
    }
    folder.mkdir(parents=True, exist_ok=True)
    for side, schema in schemas.items():
        path = folder / f"{side}.schema.json"
        path.write_text(schema.model_dump_json(), encoding="utf-8")
    rows = [[str(n), "12"[n % 2], f"Private Person {n}"] for n in range(1, 9)]
    table(folder / "source" / "MOV.csv", ["COD", "SIT", "NOM"], rows)
    table(
        folder / "target" / "sales.csv",
        ["id", "status", "buyer"],
        [[n, STATUS[s], b] for n, s, b in rows],
    )
    return folder


class ScriptedModel:
    """Answers call after call with the links given, and keeps what it was sent."""

    def __init__(self, *answers: list[Link], last: Callable[[], None] | None = None) -> None:
        self.answers = list(answers)
        self.sent: list[str] = []
        self.last = last

    def __call__(self, *, system: str, user: str, settings: CallSettings) -> RawResult:
        self.sent.append(user)
        if not self.answers:
            if self.last is None:
                raise AssertionError("one model call too many")
            self.last()
        found = re.search(r"<schema_data>\n(.*)\n</schema_data>", user, re.DOTALL)
        assert found is not None
        payload = json.loads(found.group(1))
        ids = {
            f"{c['table']}.{c['name']}": c["id"]
            for c in payload["source_columns"] + payload["target_columns"]
        }
        empty = {
            "to": "", "factor": "", "ndigits": 0, "mapping": [], "format": "",
            "output": "", "separator": "", "index": 0,
        }  # fmt: skip
        mappings = []
        for target, source, steps in self.answers.pop(0):
            full = []
            for step in steps:
                pairs = [
                    {"source_code": k, "target_value": v}
                    for k, v in step.get("mapping", {}).items()
                ]
                full.append(empty | step | {"mapping": pairs})
            mappings.append(
                {
                    "target": ids.get(target, target),
                    "sources": [ids.get(source, source)],
                    "steps": full,
                    "confidence": 0.9,
                    "evidence": "scripted",
                }
            )
        text = json.dumps({"mappings": mappings, "unmatched": []})
        return RawResult(text, "stop", settings.model, TokenUsage(1000, 100), 0.1)


@contextmanager
def session(
    dsn: str,
    thread: str,
    model: Sender,
    root: Path,
    cap: float = 5,
    trace: Trace | None = None,
) -> Iterator[Session]:
    with open_connection(dsn) as connection, open_connection(dsn) as memory:
        budget = Budget(run_limit_usd=cap, total_limit_usd=cap, ledger=ThreadLedger(memory, thread))
        trace = trace or NoTrace()
        client = make_client(model, CallSettings(), root / "cache", budget, trace)
        tools = Tools(client, MemoryStore(memory), lambda: psycopg.connect(dsn), trace)
        yield Session(connection, tools, thread)


Open = Callable[[str, Sender], AbstractContextManager[Session]]


def review_of(state: dict[str, Any], **changes: Any) -> str:
    """The review file of a careful person: read, change what is needed, approve."""
    from structa_agent.review import render_review

    data = yaml.safe_load(render_review("t", state))
    data |= {"decision": "approve", "reviewer": "ana"} | changes
    return yaml.safe_dump(data)


if __name__ == "__main__":
    database, name, folder, out, llm_root = sys.argv[1:]
    # The approval is stored, then the process dies inside the correction call.
    dying = ScriptedModel([ID, BUYER, PARTIAL], last=lambda: os._exit(9))
    with session(database, name, dying, Path(llm_root)) as running:
        first = running.start(
            Path(folder), Path(out), CallSettings(), constants={}, use_memory=False
        )
        running.resume(review_of(first))
