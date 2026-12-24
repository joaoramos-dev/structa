"""Correction memory and checkpoints in PostgreSQL, in a schema of their own."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any, LiteralString

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg.rows import DictRow, dict_row
from psycopg.types.json import Jsonb

from structa_core.memory import MemoryEntry

SCHEMA: LiteralString = "structa_agent"

_SETUP: LiteralString = """
CREATE SCHEMA IF NOT EXISTS structa_agent;
CREATE TABLE IF NOT EXISTS structa_agent.memory (
    key text PRIMARY KEY,
    entry jsonb NOT NULL,
    approved_by text NOT NULL,
    thread text NOT NULL,
    approved_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS structa_agent.spending (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    thread text NOT NULL,
    label text NOT NULL,
    usd numeric NOT NULL,
    settled boolean NOT NULL DEFAULT false,
    at timestamptz NOT NULL DEFAULT now()
);
"""


class BusyError(RuntimeError):
    """Another process is working on the same thread."""


@contextmanager
def open_connection(dsn: str) -> Iterator[psycopg.Connection[DictRow]]:
    with psycopg.connect(
        dsn,
        autocommit=True,
        row_factory=dict_row,
        connect_timeout=5,
        options=f"-c search_path={SCHEMA}",
    ) as connection:
        connection.execute(_SETUP)
        yield connection


def checkpointer(connection: psycopg.Connection[DictRow]) -> PostgresSaver:
    # The state is plain JSON types, so nothing else may be rebuilt from a checkpoint.
    saver = PostgresSaver(connection, serde=JsonPlusSerializer(allowed_msgpack_modules=None))
    saver.setup()
    return saver


@contextmanager
def only_one(connection: psycopg.Connection[DictRow], thread: str) -> Iterator[None]:
    """Two people resuming the same thread at once would run it twice."""
    number = int.from_bytes(hashlib.sha256(thread.encode()).digest()[:8], signed=True)
    row = connection.execute("SELECT pg_try_advisory_lock(%s) AS free", (number,)).fetchone()
    if row is None or not row["free"]:
        raise BusyError(f"{thread}: another process is working on it")
    try:
        yield
    finally:
        connection.execute("SELECT pg_advisory_unlock(%s)", (number,))


class ThreadLedger:
    """What one migration spent, over every process that worked on it."""

    def __init__(self, connection: psycopg.Connection[DictRow], thread: str) -> None:
        self.connection = connection
        self.thread = thread

    def spent(self) -> float:
        row = self.connection.execute(
            "SELECT coalesce(sum(usd), 0) AS usd FROM structa_agent.spending WHERE thread = %s",
            (self.thread,),
        ).fetchone()
        return float(row["usd"]) if row else 0.0

    def reserve(self, usd: float, label: str) -> int:
        row = self.connection.execute(
            "INSERT INTO structa_agent.spending (thread, label, usd) VALUES (%s, %s, %s) "
            "RETURNING id",
            (self.thread, label, round(usd, 6)),
        ).fetchone()
        if row is None:
            raise RuntimeError("the reservation returned no id")
        return int(row["id"])

    def settle(self, entry: int, usd: float, label: str) -> None:
        self.connection.execute(
            "UPDATE structa_agent.spending SET usd = %s, settled = true WHERE id = %s",
            (round(usd, 6), entry),
        )


class MemoryStore:
    def __init__(self, connection: psycopg.Connection[DictRow]) -> None:
        self.connection = connection

    def entries(self) -> list[MemoryEntry]:
        rows = self.connection.execute(
            "SELECT entry FROM structa_agent.memory ORDER BY key"
        ).fetchall()
        return [MemoryEntry.model_validate(row["entry"]) for row in rows]

    def listing(self) -> list[dict[str, Any]]:
        return self.connection.execute(
            "SELECT * FROM structa_agent.memory ORDER BY approved_at, key"
        ).fetchall()

    def save(self, entries: Sequence[MemoryEntry], *, approved_by: str, thread: str) -> None:
        """All or nothing. Saving the same entries again changes nothing but the date."""
        with self.connection.transaction():
            for entry in entries:
                self.connection.execute(
                    "INSERT INTO structa_agent.memory (key, entry, approved_by, thread) "
                    "VALUES (%s, %s, %s, %s) ON CONFLICT (key) DO UPDATE SET "
                    "entry = excluded.entry, approved_by = excluded.approved_by, "
                    "thread = excluded.thread, approved_at = now()",
                    (entry.key(), Jsonb(entry.model_dump(mode="json")), approved_by, thread),
                )

    def delete(self, key: str) -> bool:
        found = self.connection.execute("DELETE FROM structa_agent.memory WHERE key = %s", (key,))
        return found.rowcount == 1
