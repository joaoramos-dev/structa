"""Reproducible evaluation reports: JSON per split and a Markdown summary (ADR 0004)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from structa_core.gold import DatasetSplit, GoldStandard
from structa_core.prediction import PredictionSet
from structa_evals.metrics import Metrics, Proportion, breakdown, outcomes, summarize

ERRORS_LISTED = 10

LABELS = {
    "accuracy": "Acerto da decisão",
    "top1": "Primeiro candidato certo (top-1)",
    "top3": "Certo entre os 3 primeiros (top-3)",
    "link_precision": "Precisão dos vínculos propostos",
    "link_coverage": "Cobertura das colunas com par",
    "no_match_precision": 'Precisão do "sem par"',
    "no_match_recall": 'Cobertura do "sem par"',
    "auto_share": "Parcela aprovável sem correção",
    "auto_precision": "Precisão na parcela aprovável",
}

Report = dict[str, Any]


def build_report(predictions: PredictionSet, gold: GoldStandard, accept_threshold: float) -> Report:
    results = outcomes(predictions, gold, accept_threshold)

    def table(groups: dict[str, Metrics]) -> dict[str, Any]:
        return {name: metrics.to_dict() for name, metrics in groups.items()}

    errors: list[dict[str, Any]] = []
    # Errors are listed for dev only: reading test errors invites tuning against them.
    if gold.split is DatasetSplit.DEV:
        wrong = sorted(
            (o for o in results if not o.correct), key=lambda o: (-o.confidence, str(o.source))
        )
        errors = [
            {
                "source": str(o.source),
                "chosen": [str(t) for t in o.chosen],
                "gold": sorted(str(t) for t in o.gold),
                "confidence": o.confidence,
                "category": o.category.value,
                "tags": sorted(o.tags),
            }
            for o in wrong[:ERRORS_LISTED]
        ]

    return {
        "pair": predictions.pair,
        "split": predictions.split.value,
        "system": predictions.system,
        "version": predictions.version,
        "params": predictions.params,
        "accept_threshold": accept_threshold,
        "columns": len(results),
        "overall": summarize(results).to_dict(),
        "by_category": table(breakdown(results, lambda o: [o.category.value])),
        "by_difficulty": table(breakdown(results, lambda o: [o.difficulty.value])),
        "by_tag": table(breakdown(results, lambda o: sorted(o.tags))),
        "cost": {"llm_calls": 0, "usd": 0.0},
        "errors": errors,
    }


def _pct(value: float) -> str:
    return f"{value * 100:.1f}".replace(".", ",")


def format_proportion(p: Proportion) -> str:
    if p.value is None:
        return f"n/d {p.hits}/{p.total}"
    low, high = p.interval
    return f"{_pct(p.value)}% [{_pct(low)}-{_pct(high)}] {p.hits}/{p.total}"


def _cell(entry: dict[str, Any] | None) -> str:
    if entry is None:
        return "—"
    return format_proportion(Proportion(entry["hits"], entry["total"]))


def _breakdown_table(reports: Sequence[Report], key: str, title: str) -> list[str]:
    names = sorted({name for r in reports for name in r[key]})
    lines = [
        "",
        f"## Acerto da decisão por {title}",
        "",
        "| Grupo | " + " | ".join(r["split"] for r in reports) + " |",
        "|---|" + "---|" * len(reports),
    ]
    for name in names:
        cells = [_cell(r[key].get(name, {}).get("accuracy")) for r in reports]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return lines


def render_markdown(reports: Sequence[Report]) -> str:
    first = reports[0]
    params = ", ".join(f"{k} = {v}" for k, v in first["params"].items())
    lines = [
        "# Relatório da linha de base",
        "",
        "Gerado por `structa-eval baseline`; não editar à mão. Método e leitura dos números: "
        "`docs/adr/0004-linha-de-base-e-metricas.md`.",
        "",
        f"- Sistema: `{first['system']}` versão {first['version']}",
        f"- Parâmetros, calibrados só no desenvolvimento: {params}",
        f"- Limiar de aprovação automática: {first['accept_threshold']}",
        "- Formato: valor [intervalo de Wilson de 95%] acertos/total",
        "",
        "## Resultado geral",
        "",
        "| Métrica | " + " | ".join(r["split"] for r in reports) + " |",
        "|---|" + "---|" * len(reports),
    ]
    for key, label in LABELS.items():
        lines.append(f"| {label} | " + " | ".join(_cell(r["overall"][key]) for r in reports) + " |")
    lines.append("| Colunas de origem | " + " | ".join(str(r["columns"]) for r in reports) + " |")
    lines += _breakdown_table(reports, "by_category", "categoria")
    lines += _breakdown_table(reports, "by_difficulty", "dificuldade")
    lines += _breakdown_table(reports, "by_tag", "etiqueta")
    lines += [
        "",
        "## Custo e tempo",
        "",
        "A linha de base não chama modelo: zero chamadas, custo zero. O tempo de execução vai "
        "para a saída de erro do comando, não para este arquivo, porque varia entre máquinas.",
    ]
    for report in reports:
        if not report["errors"]:
            continue
        lines += [
            "",
            f"## Erros mais confiantes ({report['split']})",
            "",
            "| Origem | Proposto | Gabarito | Confiança | Categoria | Etiquetas |",
            "|---|---|---|---|---|---|",
        ]
        for e in report["errors"]:
            chosen = ", ".join(f"`{t}`" for t in e["chosen"]) or "(sem par)"
            gold = ", ".join(f"`{t}`" for t in e["gold"]) or "(sem par)"
            tags = ", ".join(e["tags"])
            lines.append(
                f"| `{e['source']}` | {chosen} | {gold} | {e['confidence']} "
                f"| {e['category']} | {tags} |"
            )
    lines += [
        "",
        "O conjunto de teste roda uma vez, com os parâmetros congelados. Seus erros não são "
        "listados, para não orientar ajustes contra ele.",
    ]
    return "\n".join(lines) + "\n"
