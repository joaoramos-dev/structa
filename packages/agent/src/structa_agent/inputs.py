"""The folder being migrated: schemas, source rows and what the target holds today."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from structa_core.schema import Schema, Table
from structa_core.transforms import Value
from structa_migrate.runner import read_table

RawRows = list[tuple[Value, ...]]
NamedRows = list[dict[str, Value]]


@dataclass(frozen=True)
class Inputs:
    source: Schema
    target: Schema
    raw: Mapping[str, RawRows]
    source_rows: Mapping[str, NamedRows]
    target_rows: Mapping[str, NamedRows]
    digest: str


def _named(table: Table, rows: RawRows) -> NamedRows:
    names = [c.name for c in table.columns]
    return [dict(zip(names, row, strict=True)) for row in rows]


def load_inputs(folder: Path) -> Inputs:
    """Read FOLDER. ``target/*.csv`` is optional: rows already in use in the target."""
    source_file, target_file = folder / "source.schema.json", folder / "target.schema.json"
    source = Schema.model_validate_json(source_file.read_text(encoding="utf-8"))
    target = Schema.model_validate_json(target_file.read_text(encoding="utf-8"))
    files = [source_file, target_file]
    raw: dict[str, RawRows] = {}
    for table in source.tables:
        files.append(folder / "source" / f"{table.name}.csv")
        raw[table.name] = read_table(files[-1], table)
    target_rows: dict[str, NamedRows] = {}
    for table in target.tables:
        path = folder / "target" / f"{table.name}.csv"
        if path.exists():
            files.append(path)
            target_rows[table.name] = _named(table, read_table(path, table))
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.name.encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return Inputs(
        source=source,
        target=target,
        raw=raw,
        source_rows={t.name: _named(t, raw[t.name]) for t in source.tables},
        target_rows=target_rows,
        digest=digest.hexdigest(),
    )
