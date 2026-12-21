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


SPEC_LABELS = {
    "spec_accuracy": "Especificação certa (vínculo e transformação)",
    "transform_accuracy": "Transformação certa, dado o vínculo certo",
    "candidate_coverage": "Cobertura da busca de candidatos",
}


def build_report(
    predictions: PredictionSet,
    gold: GoldStandard,
    accept_threshold: float,
    *,
    cost: dict[str, Any] | None = None,
    specification: dict[str, Any] | None = None,
) -> Report:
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

    report: Report = {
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
        "cost": cost if cost is not None else {"llm_calls": 0, "usd": 0.0},
        "errors": errors,
    }
    if specification is not None:
        report["specification"] = specification
    return report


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


def _cost_lines(reports: Sequence[Report]) -> list[str]:
    if all(r["cost"]["llm_calls"] == 0 for r in reports):
        return [
            "",
            "## Custo e tempo",
            "",
            "A linha de base não chama modelo: zero chamadas, custo zero. O tempo de execução vai "
            "para a saída de erro do comando, não para este arquivo, porque varia entre máquinas.",
        ]
    rows = [
        ("Chamadas ao modelo", "llm_calls", "{}"),
        ("Custo (US$)", "usd", "{:.4f}"),
        ("Tokens de entrada", "input_tokens", "{}"),
        ("Tokens de saída (inclui raciocínio)", "output_tokens", "{}"),
        ("Latência somada (s)", "latency_s", "{:.1f}"),
    ]
    lines = [
        "",
        "## Custo e tempo",
        "",
        "Custo e latência da primeira execução de cada chamada, gravados no cache de "
        "respostas; reexecutar a partir do cache não gasta nada. O custo usa o preço pago do "
        "provedor, mesmo quando o nível gratuito respondeu.",
        "",
        "| Item | " + " | ".join(r["split"] for r in reports) + " |",
        "|---|" + "---|" * len(reports),
    ]
    for label, key, fmt in rows:
        cells = [fmt.format(r["cost"][key]) for r in reports]
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return lines


def _spec_lines(reports: Sequence[Report]) -> list[str]:
    if not any("specification" in r for r in reports):
        return []
    lines = [
        "",
        "## Especificação de mapeamento",
        "",
        "| Métrica | " + " | ".join(r["split"] for r in reports) + " |",
        "|---|" + "---|" * len(reports),
    ]
    for key, label in SPEC_LABELS.items():
        cells = [_cell(r.get("specification", {}).get(key)) for r in reports]
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    issues = [str(r.get("specification", {}).get("issues", 0)) for r in reports]
    lines.append("| Problemas de validação registrados | " + " | ".join(issues) + " |")
    return lines


def _repeat_lines(reports: Sequence[Report]) -> list[str]:
    lines: list[str] = []
    for report in reports:
        repeats = report.get("repeats", [])
        if len(repeats) < 2:
            continue
        lines += [
            "",
            f"## Variação entre execuções ({report['split']})",
            "",
            "As mesmas perguntas, feitas de novo ao modelo. O resto do relatório usa a execução 1.",
            "",
            "| Execução | Acerto da decisão | Especificação certa |",
            "|---|---|---|",
        ]
        for number, item in enumerate(repeats, start=1):
            cells = f"{_cell(item['accuracy'])} | {_cell(item['spec_accuracy'])}"
            lines.append(f"| {number} | {cells} |")
    return lines


def render_markdown(
    reports: Sequence[Report],
    *,
    title: str = "Relatório da linha de base",
    command: str = "structa-eval baseline",
    adr: str = "docs/adr/0004-linha-de-base-e-metricas.md",
    params_note: str = "Parâmetros, calibrados só no desenvolvimento",
) -> str:
    first = reports[0]
    params = ", ".join(f"{k} = {v}" for k, v in first["params"].items())
    lines = [
        f"# {title}",
        "",
        f"Gerado por `{command}`; não editar à mão. Método e leitura dos números: `{adr}`.",
        "",
        f"- Sistema: `{first['system']}` versão {first['version']}",
        f"- {params_note}: {params}",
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
    lines += _spec_lines(reports)
    lines += _repeat_lines(reports)
    lines += _breakdown_table(reports, "by_category", "categoria")
    lines += _breakdown_table(reports, "by_difficulty", "dificuldade")
    lines += _breakdown_table(reports, "by_tag", "etiqueta")
    lines += _cost_lines(reports)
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
