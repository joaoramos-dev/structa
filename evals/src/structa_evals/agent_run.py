"""Does the correction memory help, and does the review loop find errors? (ADR 0007)

Three measurements on the ``agent`` pairs, with the code the agent runs:

teach    the model maps loja_c without memory; a reviewer who knows the gold standard
         corrects it, and every approved mapping is remembered
recall   the model maps loja_d without and with that memory, several times each
planted  loja_c's right mapping gets known errors; which raise an alert, and which the
         model fixes in at most two rounds

The reviewer here never misses an error, so these numbers are an upper limit for the memory.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from structa_agent.graph import MAX_CORRECTIONS, correct_mappings, propose_mappings
from structa_agent.inputs import Inputs
from structa_core.agent_prompt import AGENT_PROMPT_VERSION, system_prompt
from structa_core.alerts import Alert, check_mappings
from structa_core.gold import GoldStandard
from structa_core.interpret import to_predictions
from structa_core.memory import (
    CODES_WEIGHT,
    RECALL_MINIMUM,
    RECALL_PER_COLUMN,
    MemoryEntry,
    recall,
    remember,
)
from structa_core.prediction import PredictionSet, ProposedMapping
from structa_core.prompt import PROMPT_VERSION
from structa_core.schema import ColumnRef
from structa_core.transforms import Identity, MapValues, ParseDate, Transform
from structa_datagen.dataset import LoadedPair
from structa_evals.llm_run import CallLog
from structa_evals.metrics import outcomes, summarize
from structa_evals.specs import right_targets
from structa_llm.client import MappingClient

GROUPS = ("shared", "swapped", "other")


def agent_settings() -> dict[str, Any]:
    """What the code fixes and the frozen configuration must repeat."""
    prompts = system_prompt(memory=True, problems=True)
    planted = repr(PLANTS)
    return {
        "prompt_version": PROMPT_VERSION,
        "agent_prompt_version": AGENT_PROMPT_VERSION,
        "prompts_sha256": hashlib.sha256(prompts.encode()).hexdigest(),
        "recall_per_column": RECALL_PER_COLUMN,
        "recall_minimum": RECALL_MINIMUM,
        "codes_weight": CODES_WEIGHT,
        "max_corrections": MAX_CORRECTIONS,
        "planted_sha256": hashlib.sha256(planted.encode()).hexdigest(),
    }


def inputs_of(loaded: LoadedPair) -> Inputs:
    """What the agent would read from the folder; the gold standard stays out."""
    return Inputs(
        source=loaded.source,
        target=loaded.target,
        raw={},
        source_rows=loaded.source_rows,
        target_rows=loaded.target_rows,
        digest="",
    )


def gold_mappings(gold: GoldStandard) -> tuple[ProposedMapping, ...]:
    return tuple(
        ProposedMapping(target=m.target, sources=m.sources, transforms=m.transforms, confidence=1.0)
        for m in gold.mappings
    )


def group_of(gold: GoldStandard) -> dict[ColumnRef, str]:
    return {
        m.target: next((g for g in ("shared", "swapped") if g in m.tags), "other")
        for m in gold.mappings
    }


@dataclass(frozen=True)
class Run:
    predictions: PredictionSet
    right: frozenset[ColumnRef]
    entry: dict[str, Any]


def map_once(
    client: MappingClient, loaded: LoadedPair, memory: Sequence[MemoryEntry], name: str
) -> Run:
    inputs, gold = inputs_of(loaded), loaded.gold
    recalled = recall(memory, inputs.source, inputs.source_rows, inputs.target)
    label = f"{gold.split.value}/{gold.pair}/{name}"
    mappings, answer, issues = propose_mappings(client, inputs, recalled, label)
    linked = {s for m in mappings for s in m.sources}
    settings = client.settings
    predictions = PredictionSet(
        pair=gold.pair,
        split=gold.split,
        system=f"agent-{name}",
        version=PROMPT_VERSION,
        params={
            "provider": settings.provider,
            "model": settings.model,
            "thinking": settings.thinking,
            "recalled": len(recalled),
        },
        predictions=to_predictions(
            mappings,
            {s: c for s, c in answer.unmatched.items() if s not in linked},
            list(loaded.source.column_refs()),
        ),
        mappings=mappings,
    )
    right = right_targets(mappings, gold, loaded.source_rows, loaded.target)
    groups = group_of(gold)
    log = CallLog()
    log.record(answer.completion)
    wrong = [m.target for m in gold.mappings if m.target not in right]
    accuracy = summarize(outcomes(predictions, gold, 1.0)).accuracy
    extra = [m.target for m in mappings if m.target not in groups]
    return Run(
        predictions=predictions,
        right=right,
        entry={
            "decision": {"hits": accuracy.hits, "total": accuracy.total},
            "wrong": {g: sorted(str(t) for t in wrong if groups[t] == g) for g in GROUPS},
            "invented": sorted(str(t) for t in extra),
            "recalled": len(recalled),
            "issues": len(issues),
            "cost": log.to_dict(),
        },
    )


def teach(loaded: LoadedPair, first: Run) -> tuple[MemoryEntry, ...]:
    """What the memory holds after a perfect reviewer corrects and approves loja_c."""
    found = (
        remember(
            mapping,
            loaded.source,
            loaded.source_rows,
            loaded.target,
            corrected=mapping.target not in first.right,
        )
        for mapping in gold_mappings(loaded.gold)
    )
    return tuple(entry for entry in found if entry is not None)


def compare(without: Sequence[Run], with_memory: Sequence[Run]) -> dict[str, Any]:
    """The goal, fixed before the first call: fewer errors, and no new one on swapped codes."""

    def errors(runs: Sequence[Run], group: str) -> int:
        return sum(len(run.entry["wrong"][group]) for run in runs)

    always_right = set.intersection(*(set(run.right) for run in without))
    lost = {
        t
        for run in with_memory
        for group in GROUPS
        for t in run.entry["wrong"][group]
        if ColumnRef.parse(t) in always_right
    }
    swapped = {t for run in with_memory for t in run.entry["wrong"]["swapped"]}
    totals = {
        name: {g: errors(runs, g) for g in GROUPS}
        for name, runs in (("without", without), ("with", with_memory))
    }
    fewer = sum(totals["with"].values()) < sum(totals["without"].values())
    return {
        "errors": totals,
        "lost_with_memory": sorted(lost),
        "lost_swapped": sorted(lost & swapped),
        "goal_met": fewer and not lost & swapped,
    }


@dataclass(frozen=True)
class Plant:
    target: str
    kind: str
    sources: tuple[str, ...] | None = None  # None keeps the right ones
    transforms: tuple[Transform, ...] | None = None
    removed: bool = False


# Kinds a check can see, then kinds where every value stays valid and none can.
PLANTS = (
    Plant(
        "sales.status",
        "missing_code",
        transforms=(
            MapValues(
                mapping={"10": "pending", "20": "cancelled", "30": "paid", "40": "delivered"}
            ),
        ),
    ),
    Plant("goods.category", "codes_not_translated", transforms=(Identity(),)),
    Plant(
        "receipts.method",
        "word_the_target_does_not_use",
        transforms=(
            MapValues(mapping={"1": "pix", "2": "slip", "3": "debit_card", "4": "credit_card"}),
        ),
    ),
    Plant("members.born_on", "wrong_date_format", transforms=(ParseDate(format="%m/%d/%Y"),)),
    Plant("parcels.shipped_on", "date_not_parsed", transforms=()),
    Plant("sale_lines.quantity", "mapping_removed", removed=True),
    Plant("sales.coupon", "wrong_source", sources=("MOV_VDA.VDA_NF",)),
    Plant(
        "members.active",
        "meanings_exchanged",
        transforms=(MapValues(mapping={"1": "false", "2": "true"}),),
    ),
    Plant("receipts.amount", "wrong_unit", transforms=()),
    Plant("goods.cost", "similar_column", sources=("CAD_ITM.ITM_VL2",)),
)


def plant(gold: GoldStandard) -> tuple[ProposedMapping, ...]:
    plants = {p.target: p for p in PLANTS}
    result = []
    for mapping in gold_mappings(gold):
        error = plants.pop(str(mapping.target), None)
        if error is None:
            result.append(mapping)
        elif not error.removed:
            result.append(
                ProposedMapping(
                    target=mapping.target,
                    sources=mapping.sources
                    if error.sources is None
                    else tuple(ColumnRef.parse(s) for s in error.sources),
                    transforms=mapping.transforms if error.transforms is None else error.transforms,
                    confidence=1.0,
                )
            )
    if plants:
        raise ValueError(f"planted on unknown targets: {sorted(plants)}")
    return tuple(result)


def _alerts(loaded: LoadedPair, mappings: Sequence[ProposedMapping]) -> tuple[Alert, ...]:
    filled = {m.target for m in mappings} | {d.target for d in loaded.gold.target_defaults}
    return check_mappings(
        mappings,
        filled,
        loaded.source,
        loaded.source_rows,
        loaded.target,
        loaded.target_rows,
    )


def repair(client: MappingClient, loaded: LoadedPair) -> dict[str, Any]:
    """The correction loop, with a person who approves whatever the model proposes."""
    inputs = inputs_of(loaded)
    mappings = plant(loaded.gold)
    planted = {ColumnRef.parse(p.target) for p in PLANTS}
    first = _alerts(loaded, mappings)
    problems, rounds = first, 0
    while problems and rounds < MAX_CORRECTIONS:
        rounds += 1
        label = f"agent/{loaded.gold.pair}/planted/{rounds}"
        fixed, _ = correct_mappings(client, inputs, mappings, problems, (), label)
        mappings = tuple(({m.target: m for m in mappings} | fixed).values())
        problems = _alerts(loaded, mappings)
    right = right_targets(mappings, loaded.gold, loaded.source_rows, loaded.target)
    alerted = {a.target for a in first}
    return {
        "rounds": rounds,
        "false_alerts": sorted(str(t) for t in alerted - planted),
        "broken_by_the_correction": sorted(
            str(m.target)
            for m in loaded.gold.mappings
            if m.target not in right and m.target not in planted
        ),
        "errors": [
            {
                "target": p.target,
                "kind": p.kind,
                "alerts": [a.code.value for a in first if str(a.target) == p.target],
                "fixed": ColumnRef.parse(p.target) in right,
            }
            for p in PLANTS
        ],
    }


def _pct(hits: int, total: int) -> str:
    return f"{100 * hits / total:.1f}%".replace(".", ",") + f" ({hits}/{total})"


KINDS = {
    "missing_code": "código fora da tradução",
    "codes_not_translated": "códigos copiados sem traduzir",
    "word_the_target_does_not_use": "tradução para palavra que o destino não usa",
    "wrong_date_format": "dia e mês trocados no formato",
    "date_not_parsed": "data copiada sem converter",
    "mapping_removed": "vínculo apagado",
    "wrong_source": "coluna de origem errada, com outro tipo de conteúdo",
    "meanings_exchanged": "significado dos códigos trocado",
    "wrong_unit": "centavos tratados como reais",
    "similar_column": "coluna parecida no lugar da certa (preço por custo)",
}


def render_agent(report: Mapping[str, Any]) -> str:
    recall_report, planted = report["recall"], report["planted"]
    total = report["mappings"]
    names = {"without": "Sem memória", "with": "Com memória"}
    lines = [
        "# Medição do agente",
        "",
        "Gerado por `structa-eval agent`; não editar à mão. "
        "Método e leitura: `docs/adr/0007-agente-e-memoria.md`.",
        "",
        "Os dados foram criados para este teste, com convenções que se repetem entre as duas "
        "lojas. Os números mostram se o mecanismo funciona, não quanto renderia em um sistema "
        "real. O revisor simulado conhece o gabarito e não erra.",
        "",
        "## Memória: loja_d depois de ensinar com a loja_c",
        "",
        "Vínculo certo tem a origem certa e produz os mesmos valores do gabarito.",
        "",
        "| Modo | Execução | Vínculos certos | Erros `shared` | Erros `swapped` | Outros erros "
        "| Lembrados | US$ |",
        "|---|---:|---|---:|---:|---:|---:|---:|",
    ]
    for mode, label in names.items():
        for number, run in enumerate(recall_report["runs"][mode], start=1):
            wrong = {g: len(run["wrong"][g]) for g in GROUPS}
            usd = f"{run['cost']['usd']:.4f}".replace(".", ",")
            lines.append(
                f"| {label} | {number} | {_pct(total - sum(wrong.values()), total)} "
                f"| {wrong['shared']} | {wrong['swapped']} | {wrong['other']} "
                f"| {run['recalled']} | {usd} |"
            )
    goal = recall_report["comparison"]
    lines += [
        "",
        "Meta, fixada antes da primeira chamada: menos erros com memória e nenhum erro novo nos "
        f"códigos trocados. **{'Atingida' if goal['goal_met'] else 'Não atingida'}.**",
        "",
        "Certos em todas as execuções sem memória e errados em alguma com memória: "
        + (", ".join(f"`{t}`" for t in goal["lost_with_memory"]) or "nenhum")
        + ".",
        "",
        "### Colunas erradas",
        "",
        "| Coluna | Grupo | Sem memória | Com memória |",
        "|---|---|---:|---:|",
    ]
    rows: dict[tuple[str, str], dict[str, int]] = {}
    for mode in names:
        for run in recall_report["runs"][mode]:
            for group in GROUPS:
                for target in run["wrong"][group]:
                    counts = rows.setdefault((group, target), dict.fromkeys(names, 0))
                    counts[mode] += 1
    repeats = len(recall_report["runs"]["with"])
    lines += [
        f"| `{target}` | {group} | {n['without']}/{repeats} | {n['with']}/{repeats} |"
        for (group, target), n in sorted(rows.items())
    ]
    taught = report["teach"]
    wrong_taught = sum(len(taught["wrong"][g]) for g in GROUPS)
    lines += [
        "",
        f"Na loja_c, sem memória, o modelo acertou {_pct(total - wrong_taught, total)} dos "
        f"vínculos. A memória ficou com {taught['remembered']} vínculos aprovados, "
        f"{taught['corrected']} deles corrigidos pelo revisor.",
        "",
        "## Erros plantados na loja_c",
        "",
        f"Correção do modelo em no máximo {MAX_CORRECTIONS} rodadas, {len(planted)} execuções.",
        "",
        "| Erro | Coluna | Alerta | Corrigido |",
        "|---|---|---|---:|",
    ]
    for index, error in enumerate(planted[0]["errors"]):
        fixed = sum(run["errors"][index]["fixed"] for run in planted)
        alerts = ", ".join(f"`{a}`" for a in error["alerts"]) or "nenhum"
        lines.append(
            f"| {KINDS[error['kind']]} | `{error['target']}` | {alerts} | {fixed}/{len(planted)} |"
        )
    seen = sum(bool(e["alerts"]) for e in planted[0]["errors"])
    broken = sorted({t for run in planted for t in run["broken_by_the_correction"]})
    lines += [
        "",
        f"Detectados: {seen} de {len(PLANTS)}. Alertas falsos: "
        f"{len(planted[0]['false_alerts'])}. Vínculos certos estragados pela correção: "
        + (", ".join(f"`{t}`" for t in broken) or "nenhum")
        + ".",
        "",
        "Os erros sem alerta deixam todos os valores válidos. Só a revisão de uma pessoa os pega.",
    ]
    return "\n".join(lines) + "\n"
