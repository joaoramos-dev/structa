"""The delivery report: the migration report plus who decided what (in Portuguese)."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from structa_core.alerts import Alert, AlertCode
from structa_core.assemble import Assembly
from structa_core.text import visible
from structa_migrate.report import render_report
from structa_migrate.runner import MigrationError, Outcome

REASONS = {
    AlertCode.UNTRANSLATED_CODE: "código sem tradução",
    AlertCode.INVALID_VALUE: "valor que a transformação não converte",
    AlertCode.OUTSIDE_TARGET_CODES: "valor que o destino não usa",
    AlertCode.EMPTY_COLUMN: "coluna chega vazia",
    AlertCode.NOT_FILLED: "nenhuma origem preenche a coluna",
    AlertCode.REJECTED: "linhas recusadas pelo banco",
}


def _text(value: object) -> str:
    """One table cell: text from outside breaks no table and becomes no link or HTML."""
    text = " ".join(visible(str(value)).split())
    return re.sub(r"([\\|<\[`])", r"\\\1", text) or "—"


def render_agent_report(
    assembly: Assembly,
    outcome: Outcome,
    problems: Sequence[Alert],
    history: Sequence[Mapping[str, Any]],
    corrections: int,
) -> str:
    if assembly.spec is None:
        raise MigrationError("no specification")
    lines = [render_report(assembly.spec, outcome).rstrip("\n"), "", "## Problemas restantes", ""]
    if problems:
        lines += ["| Coluna de destino | Problema | Linhas | Códigos |", "|---|---|---:|---|"]
        lines += [
            f"| {p.target} | {REASONS[p.code]} | {p.count} | {_text(', '.join(p.values))} |"
            for p in problems
        ]
    else:
        lines.append("Nenhum.")
    if assembly.left_out:
        lines += ["", "## Fora da migração, aceito na revisão", ""]
        lines += [f"- {_text(item)}" for item in assembly.left_out]
    lines += [
        "",
        "## Revisões",
        "",
        f"Correções propostas pelo modelo depois da simulação: {corrections}.",
        "",
        "| Rodada | Revisor | Vínculos corrigidos | Alertas aceitos |",
        "|---:|---|---|---|",
    ]
    lines += [
        f"| {h['round']} | {_text(h['reviewer'])} | {_text(', '.join(h['corrected']))} "
        f"| {_text(', '.join(h['accepted']))} |"
        for h in history
    ]
    return "\n".join(lines) + "\n"
