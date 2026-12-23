"""Does the data arrive right? Migrate with each mapping and compare the target (ADR 0006).

The migration runs on PostgreSQL with the same code a user runs, inside a transaction that
is always undone. A cell is right when the expected row exists and holds the expected value;
a row is right when all its cells are. Constants set by a person are given to every mapper
and not counted as cells, because no mapper could know them.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg

from structa_core.assemble import Assembly, assemble, proposed_mappings
from structa_core.migration import MigrationSpec, spec_from_gold
from structa_core.prediction import PredictionSet
from structa_core.schema import ColumnRef, Table
from structa_core.transforms import Default, Value, normalize
from structa_datagen.dataset import LoadedPair
from structa_evals.metrics import Proportion
from structa_evals.report import Report, format_proportion
from structa_migrate.runner import MigrationError, migrate

SYSTEMS = {
    "baseline": "Linha de base",
    "llm-single": "Modelo, chamada única",
    "llm-pipeline": "Modelo, por tabela",
}
GOLD_LABEL = "Gabarito (limite superior)"
# Never the target's own name: the database may hold a real migration.
SCRATCH_SYSTEM = "structa_eval_scratch"


@dataclass(frozen=True)
class Delivery:
    rows: Proportion
    cells: Proportion
    tables: Proportion
    rejected: int
    failure: str | None


def constants(loaded: LoadedPair) -> dict[ColumnRef, Default]:
    return {
        d.target: t
        for d in loaded.gold.target_defaults
        for t in d.transforms
        if isinstance(t, Default)
    }


def assemble_for(predictions: PredictionSet, loaded: LoadedPair) -> Assembly:
    mappings = proposed_mappings(predictions)
    return assemble(mappings, constants(loaded), loaded.source, loaded.target)


def _key(table: Table, row: dict[str, Value]) -> tuple[Value, ...]:
    return tuple(row[name] for name in table.primary_key)


def _loaded(connection: psycopg.Connection, table: Table) -> list[dict[str, Value]]:
    columns = ", ".join(f'"{c.name}"::text' for c in table.columns)
    query = f'SELECT {columns} FROM "{SCRATCH_SYSTEM}"."{table.name}"'  # noqa: S608
    return [
        {c.name: normalize(v, c.type) for c, v in zip(table.columns, row, strict=True)}
        for row in connection.execute(query.encode()).fetchall()
    ]


def measure(
    connection: psycopg.Connection, spec: MigrationSpec | None, loaded: LoadedPair
) -> Delivery:
    target = loaded.target.model_copy(update={"system": SCRATCH_SYSTEM})
    arrived: dict[str, list[dict[str, Value]]] = {}
    rejected = 0
    failure = "no table could be assembled" if spec is None else None
    if spec is not None:
        spec = spec.model_copy(update={"target_system": SCRATCH_SYSTEM})
        rows = {
            t.name: [tuple(r[c.name] for c in t.columns) for r in loaded.source_rows[t.name]]
            for t in loaded.source.tables
        }
        with connection.transaction(force_rollback=True):
            try:
                outcome = migrate(connection, spec, loaded.source, target, rows, commit=True)
            except MigrationError as exc:
                failure = str(exc)
            else:
                rejected = len({(r.target_table, r.source_row) for r in outcome.rejects})
                for rule in spec.tables:
                    arrived[rule.target] = _loaded(connection, target.table(rule.target))

    fixed = constants(loaded)
    row_hits = row_total = cell_hits = cell_total = 0
    for table in target.tables:
        found = {_key(table, row): row for row in arrived.get(table.name, [])}
        for raw in loaded.target_rows[table.name]:
            expected = {c.name: normalize(raw[c.name], c.type) for c in table.columns}
            actual = found.get(_key(table, expected))
            row_total += 1
            row_hits += actual == expected
            for name, value in expected.items():
                if value is None or ColumnRef(table=table.name, column=name) in fixed:
                    continue
                cell_total += 1
                cell_hits += actual is not None and actual[name] == value
    return Delivery(
        rows=Proportion(row_hits, row_total),
        cells=Proportion(cell_hits, cell_total),
        tables=Proportion(len(arrived), len(target.tables)),
        rejected=rejected,
        failure=failure,
    )


def _entry(delivery: Delivery) -> dict[str, Any]:
    def count(p: Proportion) -> dict[str, int]:
        return {"hits": p.hits, "total": p.total}

    return {
        "rows": count(delivery.rows),
        "cells": count(delivery.cells),
        "tables": count(delivery.tables),
        "rejected_rows": delivery.rejected,
        "failure": delivery.failure,
    }


def delivery_report(connection: psycopg.Connection, loaded: LoadedPair, reports: Path) -> Report:
    """Measure every mapper with predictions on disk, and the gold mapping."""
    split = loaded.gold.split.value
    systems: dict[str, Any] = {}
    for name in SYSTEMS:
        path = reports / name / f"{split}.predictions.json"
        if not path.exists():
            continue
        predictions = PredictionSet.model_validate_json(path.read_text(encoding="utf-8"))
        assembly = assemble_for(predictions, loaded)
        report = json.loads((reports / name / f"{split}.json").read_text(encoding="utf-8"))
        systems[name] = {
            "accuracy": report["overall"]["accuracy"],
            "usd": report["cost"]["usd"],
            "latency_s": report["cost"].get("latency_s", 0.0),
            **_entry(measure(connection, assembly.spec, loaded)),
        }
    systems["gold"] = _entry(measure(connection, spec_from_gold(loaded.gold), loaded))
    return {"pair": loaded.gold.pair, "split": split, "systems": systems}


def _share(entry: dict[str, int]) -> str:
    # No interval: rows of one table share their mapping, so they are not independent.
    value = f"{100 * entry['hits'] / entry['total']:.1f}".replace(".", ",")
    return f"{value}% ({entry['hits']}/{entry['total']})"


def _row(name: str, item: dict[str, Any]) -> str:
    if name == "gold":
        label, accuracy, usd, latency = GOLD_LABEL, "—", "—", "—"
    else:
        label = SYSTEMS[name]
        hits = item["accuracy"]
        accuracy = format_proportion(Proportion(hits["hits"], hits["total"]))
        usd = f"{item['usd']:.4f}".replace(".", ",")
        latency = f"{item['latency_s']:.1f}".replace(".", ",")
    tables = f"{item['tables']['hits']}/{item['tables']['total']}"
    cells = [label, accuracy, tables, _share(item["rows"]), _share(item["cells"])]
    return "| " + " | ".join([*cells, str(item["rejected_rows"]), usd, latency]) + " |"


def render_delivery(reports: Sequence[Report]) -> str:
    lines = [
        "# Comparação dos mapeadores e entrega no destino",
        "",
        "Gerado por `structa-eval delivery`; não editar à mão. "
        "Método e leitura dos números: `docs/adr/0006-mapeamento-com-llm.md`.",
        "",
        "Cada mapeamento migra os dados de verdade no PostgreSQL, e o resultado é comparado com "
        "o destino esperado. Linha certa tem todas as células certas. As constantes definidas "
        "por uma pessoa são dadas a todos e não contam como célula. Linhas e células não têm "
        "intervalo de confiança porque as de uma mesma tabela dependem do mesmo mapeamento.",
    ]
    for report in reports:
        lines += [
            "",
            f"## {report['split']}",
            "",
            "| Mapeador | Acerto da decisão | Tabelas carregadas | Linhas certas | Células certas "
            "| Linhas rejeitadas | Custo (US$) | Latência somada (s) |",
            "|---|---|---|---|---|---|---|---|",
        ]
        lines += [_row(name, item) for name, item in report["systems"].items()]
        for name, item in report["systems"].items():
            if item["failure"]:
                lines += ["", f"Não migrou: {SYSTEMS.get(name, name)} ({item['failure']})."]
    return "\n".join(lines) + "\n"
