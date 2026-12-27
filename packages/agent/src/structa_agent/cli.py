"""Command line: structa-agent {preview,start,show,resume,memory}.

preview FOLDER               print what start would send to the model; sends nothing
start FOLDER --thread NAME   propose a mapping and pause for review
show THREAD                  write the review file of the pending proposal
resume THREAD --review FILE  hand in the review; without --review, continue after an error
memory list | memory delete KEY

FOLDER holds source.schema.json, target.schema.json, source/*.csv and, optionally,
target/*.csv with rows already in use in the target. The state is in DATABASE_URL.
"""

from __future__ import annotations

import argparse
import io
import os
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import psycopg
from pydantic import ValidationError

from structa_agent.graph import InputsChangedError, Tools, recall_for
from structa_agent.inputs import load_inputs
from structa_agent.preview import render_preview
from structa_agent.review import ReviewError, render_review
from structa_agent.session import DEFAULT_CAP_USD, Session, SessionError
from structa_agent.store import BusyError, MemoryStore, ThreadLedger, open_connection
from structa_core.agent_prompt import AGENT_PROMPT_VERSION
from structa_core.prompt import PROMPT_VERSION
from structa_llm.budget import Budget, BudgetExceededError
from structa_llm.cache import ResponseCache
from structa_llm.client import CallSettings, MappingClient, ProviderError, RawResult, Sender
from structa_llm.options import add_call_options, add_model_options, sender_for
from structa_llm.trace import NoTrace, Trace, langfuse_trace, new_trace_id
from structa_migrate.runner import MAX_TEXT_BYTES, MigrationError, read_text

OUTPUT = Path("migration-output")
_THREAD = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,62}")

STATUS = {
    "waiting": "esperando revisão",
    "approved": "interrompida depois da aprovação",
    "rejected": "rejeitada; nada foi entregue",
    "delivered": "entregue",
    "delivered_with_problems": "entregue com problemas; veja report.md",
}


def _thread(text: str) -> str:
    # It names a folder too, so it cannot hold a path.
    if not _THREAD.fullmatch(text):
        raise argparse.ArgumentTypeError("use letters, digits, - and _, up to 63")
    return text


def _constant(text: str) -> tuple[str, str]:
    name, sep, value = text.partition("=")
    if not sep:
        raise argparse.ArgumentTypeError("expected table.column=value")
    return name, value


def make_client(
    sender: Sender,
    settings: CallSettings,
    cache: Path,
    budget: Budget,
    trace: Trace | None = None,
) -> MappingClient:
    return MappingClient(
        sender=sender,
        cache=ResponseCache(cache),
        budget=budget,
        settings=settings,
        prompt_version=f"{PROMPT_VERSION}+agent{AGENT_PROMPT_VERSION}",
        trace=trace,
    )


def _no_model(*, system: str, user: str, settings: CallSettings) -> RawResult:
    raise ProviderError("this command never calls a model")


def _summary(session: Session, state: dict[str, Any]) -> None:
    print(f"{session.thread}: {STATUS[state['status']]}")
    if session.waiting():
        if state.get("error"):
            print(f"problem: {state['error']}")
        print(
            f"{len(state['mappings'])} mappings, {len(state['alerts'])} alerts, "
            f"{state['recalled']} recalled, correction round {state['round']}"
        )
        print(f"next: structa-agent show {session.thread}")
    elif state["status"].startswith("delivered"):
        print(f"files in {state['out']}; {state['remembered']} mappings remembered")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="structa-agent")
    commands = parser.add_subparsers(dest="command", required=True)

    preview = commands.add_parser("preview", help="print what start would send; sends nothing")
    preview.add_argument("folder", type=Path)
    preview.add_argument("--no-memory", action="store_true", help="as in start")

    start = commands.add_parser("start", help="propose a mapping and pause for review")
    start.add_argument("folder", type=Path)
    start.add_argument("--thread", type=_thread, required=True)
    start.add_argument("--out", type=Path, help=f"default: {OUTPUT}/THREAD")
    start.add_argument(
        "--constant",
        type=_constant,
        action="append",
        default=[],
        help="fixed value for a target column: table.column=value",
    )
    start.add_argument("--no-memory", action="store_true", help="do not recall past approvals")
    start.add_argument(
        "--cap",
        type=float,
        default=DEFAULT_CAP_USD,
        help="most US$ this migration may spend, resumes included",
    )
    start.add_argument(
        "--trace",
        action="store_true",
        help="send steps, times and costs to Langfuse; never names, samples or answers",
    )
    add_model_options(start)

    show = commands.add_parser("show", help="write the review file")
    show.add_argument("thread", type=_thread)
    show.add_argument("--review", type=Path, help=f"default: {OUTPUT}/THREAD/review.yaml")
    show.add_argument("--force", action="store_true", help="overwrite an existing file")

    resume = commands.add_parser("resume", help="hand in a review, or continue after an error")
    resume.add_argument("thread", type=_thread)
    resume.add_argument("--review", type=Path)
    resume.add_argument("--cap", type=float, help="change the cap set on start, from here on")

    for command in (start, resume):
        add_call_options(command)
        command.add_argument("--llm-root", type=Path, default=OUTPUT / "llm")

    memory = commands.add_parser("memory", help="what was remembered")
    actions = memory.add_subparsers(dest="action", required=True)
    actions.add_parser("list")
    actions.add_parser("delete").add_argument("key")
    return parser


def _memory(store: MemoryStore, args: argparse.Namespace) -> int:
    if args.action == "delete":
        if not store.delete(args.key):
            raise SessionError(f"no memory with key {args.key}")
        print(f"deleted {args.key}")
        return 0
    for row in store.listing():
        entry = row["entry"]
        sources = " + ".join(f"{s['table']}.{s['name']}" for s in entry["sources"])
        mark = "corrected" if entry["corrected"] else "confirmed"
        print(
            f"{row['key']}  {entry['source_system']}: {sources} -> {entry['target']}  "
            f"{mark} by {row['approved_by']} on {row['approved_at']:%Y-%m-%d} ({row['thread']})"
        )
    return 0


def _budget(store: MemoryStore, thread: str, cap: float) -> Budget:
    ledger = ThreadLedger(store.connection, thread)
    return Budget(run_limit_usd=cap, total_limit_usd=cap, ledger=ledger)


def _preview(args: argparse.Namespace, dsn: str | None) -> int:
    inputs = load_inputs(args.folder)
    if args.no_memory:
        print(render_preview(inputs))
    elif dsn:
        with open_connection(dsn) as connection:
            print(render_preview(inputs, recall_for(MemoryStore(connection), inputs)))
    else:
        print("note: without DATABASE_URL, the memory is not included", file=sys.stderr)
        print(render_preview(inputs))
    return 0


def _run(args: argparse.Namespace, dsn: str) -> int:
    with open_connection(dsn) as connection, open_connection(dsn) as memory_connection:
        store = MemoryStore(memory_connection)
        if args.command == "memory":
            return _memory(store, args)

        def connect() -> psycopg.Connection:
            return psycopg.connect(dsn, connect_timeout=5)

        settings, sender, cap = CallSettings(), _no_model, 0.0
        cache, trace_id = OUTPUT / "llm" / "cache", None
        if args.command == "start":
            settings = CallSettings(args.provider, args.model, args.thinking)
            cap = args.cap
            trace_id = new_trace_id() if args.trace else None
        elif args.command == "resume":
            # The same model and trace from start to end, whatever the options are now.
            probe = make_client(_no_model, settings, cache, _budget(store, args.thread, 0.0))
            state = Session(connection, Tools(probe, store, connect), args.thread).state()
            settings = CallSettings(**state["settings"])
            cap = state.get("cap", DEFAULT_CAP_USD) if args.cap is None else args.cap
            trace_id = state.get("trace")
        if args.command != "show":
            sender = sender_for(
                settings.provider, offline=args.offline, accept_data_use=args.accept_data_use
            )
            cache = args.llm_root / "cache"
        trace: Trace = langfuse_trace(trace_id) if trace_id else NoTrace()
        budget = _budget(store, args.thread, cap)
        client = make_client(sender, settings, cache, budget, trace)
        session = Session(connection, Tools(client, store, connect, trace), args.thread)
        try:
            return _act(session, args, settings, budget, trace_id)
        finally:
            trace.close()


def _act(
    session: Session,
    args: argparse.Namespace,
    settings: CallSettings,
    budget: Budget,
    trace_id: str | None,
) -> int:
    if args.command == "show":
        state = session.state()
        if not session.waiting():
            _summary(session, state)
            return 0
        path: Path = args.review or OUTPUT / args.thread / "review.yaml"
        if path.exists() and not args.force:
            raise SessionError(f"{path} exists and may hold your edits; use --force")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(render_review(args.thread, state).encode("utf-8"))
        print(f"wrote {path}")
    elif args.command == "start":
        state = session.start(
            args.folder,
            args.out or OUTPUT / args.thread,
            settings,
            constants=dict(args.constant),
            use_memory=not args.no_memory,
            cap=args.cap,
            trace=trace_id,
        )
        _summary(session, state)
    else:
        text = read_text(args.review, MAX_TEXT_BYTES) if args.review else None
        state = session.resume(text)
        _summary(session, state)
        if state.get("error"):
            return 1
    if args.command != "show":
        print(f"spent US$ {budget.total_spent_usd:.4f} of {budget.total_limit_usd:.2f}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    dsn = os.environ.get("DATABASE_URL")
    if not dsn and args.command != "preview":
        print("error: DATABASE_URL is not set (see .env.example)", file=sys.stderr)
        return 1
    try:
        if args.command == "preview":
            return _preview(args, dsn)
        return _run(args, dsn or "")
    except psycopg.OperationalError:
        print("error: cannot use the database in DATABASE_URL", file=sys.stderr)
    except (ProviderError, BudgetExceededError) as exc:
        # Finished steps are kept: resume without --review goes on from here.
        print(f"stopped: {exc}", file=sys.stderr)
    except (
        SessionError,
        ReviewError,
        BusyError,
        InputsChangedError,
        MigrationError,
        ValidationError,
        OSError,
    ) as exc:
        print(f"error: {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
