"""Command line: structa-agent {start,show,resume,memory}.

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

from structa_agent.graph import InputsChangedError, Tools
from structa_agent.review import ReviewError, render_review
from structa_agent.session import Session, SessionError
from structa_agent.store import BusyError, MemoryStore, open_connection
from structa_core.agent_prompt import AGENT_PROMPT_VERSION
from structa_core.prompt import PROMPT_VERSION
from structa_llm.budget import Budget, BudgetExceededError
from structa_llm.cache import ResponseCache
from structa_llm.client import CallSettings, MappingClient, ProviderError, RawResult, Sender
from structa_llm.options import add_call_options, add_model_options, sender_for
from structa_migrate.runner import MigrationError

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
    sender: Sender, settings: CallSettings, llm_root: Path, *, run_cap: float, phase_cap: float
) -> MappingClient:
    return MappingClient(
        sender=sender,
        cache=ResponseCache(llm_root / "cache"),
        budget=Budget(
            run_limit_usd=run_cap, phase_limit_usd=phase_cap, ledger=llm_root / "ledger.jsonl"
        ),
        settings=settings,
        prompt_version=f"{PROMPT_VERSION}+agent{AGENT_PROMPT_VERSION}",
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
    add_model_options(start)

    show = commands.add_parser("show", help="write the review file")
    show.add_argument("thread", type=_thread)
    show.add_argument("--review", type=Path, help=f"default: {OUTPUT}/THREAD/review.yaml")
    show.add_argument("--force", action="store_true", help="overwrite an existing file")

    resume = commands.add_parser("resume", help="hand in a review, or continue after an error")
    resume.add_argument("thread", type=_thread)
    resume.add_argument("--review", type=Path)

    for command in (start, resume):
        add_call_options(command, phase_cap=5.0)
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


def _run(args: argparse.Namespace, dsn: str) -> int:
    with open_connection(dsn) as connection, open_connection(dsn) as memory_connection:
        store = MemoryStore(memory_connection)
        if args.command == "memory":
            return _memory(store, args)

        settings = CallSettings()
        sender: Sender = _no_model
        llm_root, run_cap, phase_cap = OUTPUT / "llm", 0.0, 0.0
        if args.command == "start":
            settings = CallSettings(args.provider, args.model, args.thinking)
        elif args.command == "resume":
            # The same model from start to end, whatever the options were on resume.
            probe = make_client(sender, settings, llm_root, run_cap=0, phase_cap=0)
            tools = Tools(probe, store, lambda: psycopg.connect(dsn, connect_timeout=5))
            settings = CallSettings(**Session(connection, tools, args.thread).state()["settings"])
        if args.command != "show":
            sender = sender_for(
                settings.provider, offline=args.offline, accept_data_use=args.accept_data_use
            )
            llm_root, run_cap, phase_cap = args.llm_root, args.run_cap, args.phase_cap
        client = make_client(sender, settings, llm_root, run_cap=run_cap, phase_cap=phase_cap)
        tools = Tools(client, store, lambda: psycopg.connect(dsn, connect_timeout=5))
        session = Session(connection, tools, args.thread)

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
            )
            _summary(session, state)
        else:
            text = args.review.read_text(encoding="utf-8") if args.review else None
            state = session.resume(text)
            _summary(session, state)
            if state.get("error"):
                return 1
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        print("error: DATABASE_URL is not set (see .env.example)", file=sys.stderr)
        return 1
    try:
        return _run(args, dsn)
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
