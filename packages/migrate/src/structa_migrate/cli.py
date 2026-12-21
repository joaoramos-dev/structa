"""Command line: structa-migrate {spec,generate,simulate,run} FOLDER [--spec FILE] [--out DIR].

FOLDER holds source.schema.json, target.schema.json and source/<TABLE>.csv.
"""

from __future__ import annotations

import argparse
import io
import os
import sys
from collections.abc import Sequence
from pathlib import Path

import psycopg
from pydantic import ValidationError
from yaml import YAMLError

from structa_core.etl_sql import generate, render_script
from structa_core.gold import load_gold
from structa_core.migration import MigrationSpec, load_spec, spec_from_gold
from structa_core.schema import Schema
from structa_migrate.report import rejects_csv, render_report
from structa_migrate.runner import MigrationError, migrate, read_table


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    print(f"wrote {path}")


def _schema(path: Path) -> Schema:
    return Schema.model_validate_json(path.read_text(encoding="utf-8"))


def _execute(
    spec: MigrationSpec, source: Schema, target: Schema, folder: Path, out: Path, *, commit: bool
) -> None:
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        raise MigrationError("DATABASE_URL is not set (see .env.example)")
    rows = {
        name: read_table(folder / "source" / f"{name}.csv", source.table(name))
        for name in {rule.source for rule in spec.tables}
    }
    try:
        connection = psycopg.connect(dsn, connect_timeout=5)
    except psycopg.Error as exc:
        raise MigrationError("cannot connect to the database in DATABASE_URL") from exc
    with connection:
        outcome = migrate(connection, spec, source, target, rows, commit=commit)

    report = render_report(spec, outcome)
    _write(out / "report.md", report)
    _write(out / "rejects.csv", rejects_csv(outcome))
    print(f"\n{report}")


def _run(args: argparse.Namespace) -> None:
    folder: Path = args.folder
    out: Path = args.out
    if args.command == "spec":
        gold = load_gold((folder / "gold.yaml").read_text(encoding="utf-8"))
        _write(out / "spec.yaml", spec_from_gold(gold).to_yaml())
        return

    spec_path: Path = args.spec or folder / "spec.yaml"
    spec = load_spec(spec_path.read_text(encoding="utf-8"))
    source = _schema(folder / "source.schema.json")
    target = _schema(folder / "target.schema.json")
    if args.command == "generate":
        _write(out / "migration.sql", render_script(generate(spec, source, target), spec))
    else:
        _execute(spec, source, target, folder, out, commit=args.command == "run")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="structa-migrate")
    parser.add_argument(
        "command",
        choices=["spec", "generate", "simulate", "run"],
        help="spec: write the specification of a gold standard; generate: write the SQL script; "
        "simulate: run everything and undo it; run: load the target tables",
    )
    parser.add_argument("folder", type=Path, help="schemas and source/*.csv")
    parser.add_argument("--spec", type=Path, help="default: FOLDER/spec.yaml")
    parser.add_argument("--out", type=Path, default=Path("migration-output"))
    args = parser.parse_args(argv)
    if isinstance(sys.stdout, io.TextIOWrapper):
        # The report has accents, and Windows consoles do not default to UTF-8.
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        _run(args)
    except (MigrationError, ValidationError, YAMLError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
