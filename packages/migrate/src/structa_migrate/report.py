"""Human-readable report of a migration (in Portuguese, like the other reports)."""

from __future__ import annotations

import csv
import io
import re
from collections import Counter

from structa_core.etl_sql import RejectCode
from structa_core.migration import MigrationSpec
from structa_core.text import visible
from structa_migrate.runner import Outcome

REASONS = {
    RejectCode.NOT_A_NUMBER: "não é um número",
    RejectCode.NOT_AN_INTEGER: "não é um número inteiro",
    RejectCode.OUT_OF_RANGE: "número grande demais",
    RejectCode.NOT_A_BOOLEAN: "não é verdadeiro nem falso",
    RejectCode.NOT_A_DATE: "não é uma data válida",
    RejectCode.NOT_A_TIMESTAMP: "não é data e hora válidas",
    RejectCode.DATE_FORMAT: "data inválida ou em outro formato",
    RejectCode.UNMAPPED_CODE: "código sem tradução",
    RejectCode.REQUIRED_MISSING: "valor obrigatório ausente",
    RejectCode.PARENT_MISSING: "registro relacionado não existe",
    RejectCode.PARENT_REJECTED: "registro relacionado foi rejeitado",
    RejectCode.DUPLICATE_KEY: "chave repetida",
}


def render_report(spec: MigrationSpec, outcome: Outcome) -> str:
    source_of = {rule.target: rule.source for rule in spec.tables}
    status = (
        "Carga gravada no banco." if outcome.committed else "Simulação: nada foi gravado no banco."
    )
    lines = [
        f"# Migração {spec.source_system} para {spec.target_system}",
        "",
        status,
        "",
        "## Linhas",
        "",
        "| Origem | Destino | Lidas | Carregadas | Rejeitadas |",
        "|---|---|---:|---:|---:|",
    ]
    lines += [
        f"| {source_of[r.target_table]} | {r.target_table} | {r.source} | {r.loaded} "
        f"| {r.rejected} |"
        for r in outcome.reconciliation
        if r.metric == "rows"
    ]
    lines += [
        "",
        "## Somas",
        "",
        "Valores já convertidos para o destino. A soma carregada também foi recalculada a partir "
        "da origem, fora do banco. Valores que não puderam ser convertidos ficam fora das somas: "
        "aparecem só em Rejeitados.",
        "",
        "| Coluna | Origem | Carregada | Rejeitada |",
        "|---|---:|---:|---:|",
    ]
    lines += [
        f"| {r.target_table}.{r.target_column} | {r.source} | {r.loaded} | {r.rejected} |"
        for r in outcome.reconciliation
        if r.metric == "sum"
    ]
    lines += ["", "## Rejeitados", ""]
    if not outcome.rejects:
        lines.append("Nenhuma linha rejeitada.")
    else:
        lines += [
            "Uma linha pode ter mais de um motivo. A lista completa está em `rejects.csv`.",
            "",
            "| Coluna de destino | Motivo | Ocorrências |",
            "|---|---|---:|",
        ]
        counts = Counter((r.target_table, r.target_column, r.code) for r in outcome.rejects)
        lines += [
            f"| {table}.{column} | {REASONS[RejectCode(code)]} (`{code}`) | {count} |"
            for (table, column, code), count in sorted(counts.items())
        ]
    return "\n".join(lines) + "\n"


_FORMULA = ("=", "+", "-", "@", "\uff1d", "\uff0b", "\uff0d", "\uff20")
_NUMBER = re.compile(r"[+-]?\d+([.,]\d+)?")


def _cell(value: str | None) -> str | None:
    """A key from the source file. A spreadsheet must show it, not run it as a formula."""
    if value is None:
        return None
    text = visible(value)
    if text.lstrip().startswith(_FORMULA) and not _NUMBER.fullmatch(text):
        return "'" + text
    return text


def rejects_csv(outcome: Outcome) -> str:
    """Where each rejected row is and why. Cell values are left out on purpose."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(
        ["source_table", "source_row", "source_key", "target_table", "target_column", "code"]
    )
    for r in outcome.rejects:
        writer.writerow(
            [
                r.source_table,
                r.source_row,
                _cell(r.source_key),
                r.target_table,
                r.target_column,
                r.code,
            ]
        )
    return buffer.getvalue()
