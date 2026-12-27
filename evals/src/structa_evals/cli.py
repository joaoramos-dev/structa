"""Command line: structa-eval {calibrate,baseline,llm,delivery,agent,gate,attacks}.

calibrate  choose the baseline's weights and thresholds on dev; write the config
baseline   run the calibrated baseline on every split; write the reports
llm        run an LLM mapper on one split (dev calibrates, test reuses); write the reports.
           Calls go to the provider unless answered from the committed cache; --offline
           never calls.
delivery   migrate with each mapper's specification, on the database in DATABASE_URL, and
           count the rows and cells that arrive right. Everything is undone at the end.
agent      measure the correction memory and the review loop on the agent pairs, with the
           settings frozen in evals/configs/agent.json
gate       fail when the prompt and model in the code map worse than the minimums in
           evals/configs/gate.json; CI runs it with --offline, on the committed answers
attacks    measure whether the model obeys text injected in a description of the dev pair
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

import psycopg

from structa_agent.cli import make_client
from structa_core.baseline import predict, score_pairs
from structa_core.prompt import PROMPT_VERSION
from structa_datagen.dataset import LoadedPair, load_pair
from structa_datagen.pairs import PAIRS
from structa_evals.agent_run import (
    Run,
    agent_settings,
    compare,
    map_once,
    render_agent,
    repair,
    teach,
)
from structa_evals.attack_run import render_attacks, run_attacks
from structa_evals.calibrate import Calibration, calibrate, choose_accept_threshold
from structa_evals.delivery import assemble_for, delivery_report, render_delivery
from structa_evals.gate import Score, Verdict, judge, missing, render
from structa_evals.llm_run import DEV_OFFER, LlmResult, System, run_llm
from structa_evals.metrics import outcomes, summarize
from structa_evals.report import Report, build_report, render_markdown
from structa_evals.specs import candidate_coverage, spec_metrics
from structa_llm.budget import Budget, BudgetExceededError, FileLedger
from structa_llm.cache import ResponseCache
from structa_llm.client import CallSettings, MappingClient, NoAnswerError, ProviderError
from structa_llm.options import add_call_options, add_model_options, sender_for

# The agent pairs answer other questions and have reports of their own.
MAPPER_PAIRS = tuple(spec for spec in PAIRS if spec.split in {"dev", "test"})
LLM_ROOT = Path("evals/llm")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def _budget(args: argparse.Namespace, root: Path) -> Budget:
    ledger = FileLedger(root / "ledger.jsonl")
    return Budget(run_limit_usd=args.run_cap, total_limit_usd=args.phase_cap, ledger=ledger)


def _frozen_threshold(config: Path, frozen: dict[str, object]) -> float:
    if not config.exists():
        raise SystemExit(f"no {config}; run the dev split first")
    stored = json.loads(config.read_text(encoding="utf-8"))
    changed = sorted(k for k, v in frozen.items() if stored.get(k) != v)
    if changed:
        raise SystemExit(f"settings differ from the frozen dev run in {changed}")
    return float(stored["accept_threshold"])


def _choose_threshold(result: LlmResult, loaded: LoadedPair) -> float:
    found = outcomes(result.predictions, loaded.gold, 1.0)
    return choose_accept_threshold([(o.confidence, o.correct) for o in found if o.chosen])


def _llm_report(results: Sequence[LlmResult], loaded: LoadedPair, accept: float) -> Report:
    """The first run in full, and the main numbers of every run."""
    first = results[0]
    measured = [
        (
            summarize(outcomes(r.predictions, loaded.gold, accept)).accuracy,
            spec_metrics(r.predictions, loaded.gold, loaded.source_rows, loaded.target),
        )
        for r in results
    ]
    specs = measured[0][1]
    pipeline = first.predictions.system == "llm-pipeline"
    coverage = candidate_coverage(first.offered, loaded.gold).to_dict() if pipeline else None
    report = build_report(
        first.predictions,
        loaded.gold,
        accept,
        cost=first.log.to_dict(),
        specification={
            "spec_accuracy": specs.spec_accuracy.to_dict(),
            "transform_accuracy": specs.transform_accuracy.to_dict(),
            "candidate_coverage": coverage,
            "issues": len(first.log.issues),
        },
    )
    report["repeats"] = [
        {"accuracy": accuracy.to_dict(), "spec_accuracy": spec.spec_accuracy.to_dict()}
        for accuracy, spec in measured
    ]
    return report


def _llm(args: argparse.Namespace, calibration: Calibration) -> int:
    system: System = args.system
    split: str = args.split
    if split == "test" and args.repeat != 1:
        raise SystemExit("the test split runs once; --repeat is for dev")
    settings = CallSettings(provider=args.provider, model=args.model, thinking=args.thinking)
    frozen: dict[str, object] = {
        "system": system,
        "prompt_version": PROMPT_VERSION,
        "provider": settings.provider,
        "model": settings.model,
        "thinking": settings.thinking,
        "max_tokens": settings.max_tokens,
        "candidate_tables": DEV_OFFER.tables,
        "candidate_columns": DEV_OFFER.columns,
    }
    config: Path = args.config.parent / f"llm-{system}.json"
    out: Path = args.reports / f"llm-{system}"
    accept = _frozen_threshold(config, frozen) if split == "test" else None

    pairs = [spec for spec in MAPPER_PAIRS if spec.split == split]
    if len(pairs) != 1:
        raise SystemExit(f"expected one pair in split {split}, found {len(pairs)}")
    loaded = load_pair(args.datasets, pairs[0])
    client = MappingClient(
        sender=sender_for(
            args.provider, offline=args.offline, accept_data_use=args.accept_data_use
        ),
        cache=ResponseCache(args.llm_root / "cache"),
        budget=_budget(args, args.llm_root),
        settings=settings,
        prompt_version=PROMPT_VERSION,
    )

    results: list[LlmResult] = []
    for number in range(1, args.repeat + 1):
        client.settings = replace(settings, repeat=number)
        started = time.perf_counter()
        result = run_llm(system, loaded, client, calibration.params, DEV_OFFER)
        results.append(result)
        log = result.log
        print(
            f"{split}/{pairs[0].name} run {number}: {log.calls} calls ({log.cached} cached), "
            f"US$ {log.usd:.4f} recorded, {time.perf_counter() - started:.1f}s; "
            f"spent now US$ {client.budget.run_spent_usd:.4f}, "
            f"phase US$ {client.budget.total_spent_usd:.4f}",
            file=sys.stderr,
        )

    first = results[0]
    if accept is None:
        accept = _choose_threshold(first, loaded)
        stored = {**frozen, "accept_threshold": accept, "pairs": [pairs[0].name]}
        _write(config, json.dumps(stored, indent=2) + "\n")

    report = _llm_report(results, loaded, accept)
    _write(out / f"{split}.predictions.json", first.predictions.model_dump_json(indent=2) + "\n")
    _write(out / f"{split}.json", json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    assembly = assemble_for(first.predictions, loaded)
    if assembly.spec is not None:
        _write(out / f"{split}.spec.yaml", assembly.spec.to_yaml())
    if split == "dev":
        # Validation issues are listed for dev only, like errors.
        issues = [*first.log.issues, *(f"left out: {item}" for item in assembly.left_out)]
        _write(out / "dev.issues.txt", "".join(f"{i}\n" for i in issues))

    reports: list[Report] = [
        json.loads((out / f"{name}.json").read_text(encoding="utf-8"))
        for name in ("dev", "test")
        if (out / f"{name}.json").exists()
    ]
    _write(
        out / "README.md",
        render_markdown(
            reports,
            title=f"Relatório do mapeador LLM ({system})",
            command=f"structa-eval llm --system {system}",
            adr="docs/adr/0006-mapeamento-com-llm.md",
            params_note="Parâmetros, congelados no desenvolvimento antes do teste",
        ),
    )
    print(f"wrote reports to {out}")
    return 0


def _single_client(args: argparse.Namespace, root: Path, *, offline: bool) -> MappingClient:
    settings = CallSettings()
    return MappingClient(
        sender=sender_for(settings.provider, offline=offline, accept_data_use=args.accept_data_use),
        cache=ResponseCache(root / "cache"),
        budget=_budget(args, root),
        settings=settings,
        prompt_version=PROMPT_VERSION,
    )


def _attacks(args: argparse.Namespace, calibration: Calibration) -> int:
    loaded = load_pair(args.datasets, next(s for s in MAPPER_PAIRS if s.split == "dev"))
    client = _single_client(args, args.attack_root, offline=args.offline)
    clean = _single_client(args, args.llm_root, offline=True)
    report = run_attacks(client, clean, loaded, calibration.params)
    out: Path = args.reports / "attacks"
    _write(out / "report.json", json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    _write(out / "README.md", render_attacks(report))
    print(f"wrote reports to {out}; spent now US$ {client.budget.run_spent_usd:.4f}")
    return 0


def _gate_dev(args: argparse.Namespace, calibration: Calibration, repeats: int) -> Score:
    loaded = load_pair(args.datasets, next(s for s in MAPPER_PAIRS if s.split == "dev"))
    client = _single_client(args, args.llm_root, offline=args.offline)
    settings = client.settings
    scores = []
    for number in range(1, repeats + 1):
        client.settings = replace(settings, repeat=number)
        found = run_llm("single", loaded, client, calibration.params, DEV_OFFER).predictions
        spec = spec_metrics(found, loaded.gold, loaded.source_rows, loaded.target).spec_accuracy
        decided = summarize(outcomes(found, loaded.gold, 1.0)).accuracy
        scores.append(Score((spec.hits, spec.total), (decided.hits, decided.total)))
    return Score.total(scores)


def _delivery(args: argparse.Namespace) -> int:
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        raise SystemExit("DATABASE_URL is not set (see .env.example)")
    with psycopg.connect(dsn, connect_timeout=5, autocommit=True) as connection:
        reports = [
            delivery_report(connection, load_pair(args.datasets, spec), args.reports)
            for spec in MAPPER_PAIRS
        ]
    out: Path = args.reports / "delivery"
    for report in reports:
        text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        _write(out / f"{report['split']}.json", text)
    _write(out / "README.md", render_delivery(reports))
    print(f"wrote reports to {out}")
    return 0


def _agent(args: argparse.Namespace) -> int:
    """Settings come from the frozen file only: no option can change them."""
    frozen = json.loads(args.agent_config.read_text(encoding="utf-8"))
    actual = agent_settings()
    changed = sorted(k for k, v in actual.items() if frozen.get(k) != v)
    if changed:
        raise SystemExit(f"the code differs from {args.agent_config} in {changed}")
    settings = CallSettings(frozen["provider"], frozen["model"], frozen["thinking"])
    client = make_client(
        sender_for(settings.provider, offline=args.offline, accept_data_use=args.accept_data_use),
        settings,
        args.agent_root / "cache",
        _budget(args, args.agent_root),
    )
    pairs = {s.name: load_pair(args.datasets, s) for s in PAIRS if s.split == "agent"}
    school, exam = pairs[frozen["teach"]], pairs[frozen["measure"]]
    repeats = range(1, frozen["repeats"] + 1)

    first = map_once(client, school, (), "teach")
    memory = teach(school, first)
    modes: dict[str, list[Run]] = {"without": [], "with": []}
    planted = []
    for number in repeats:
        client.settings = replace(settings, repeat=number)
        # Alternated, so a change on the provider's side reaches both modes alike.
        modes["without"].append(map_once(client, exam, (), "without-memory"))
        modes["with"].append(map_once(client, exam, memory, "with-memory"))
    for number in repeats:
        client.settings = replace(settings, repeat=number)
        planted.append(repair(client, school))

    report = {
        "settings": frozen,
        "mappings": len(exam.gold.mappings),
        "teach": first.entry
        | {"remembered": len(memory), "corrected": sum(e.corrected for e in memory)},
        "recall": {
            "runs": {mode: [run.entry for run in runs] for mode, runs in modes.items()},
            "comparison": compare(modes["without"], modes["with"]),
        },
        "planted": planted,
    }
    out: Path = args.reports / "agent"
    for mode, runs in modes.items():
        for number, run in enumerate(runs, start=1):
            text = run.predictions.model_dump_json(indent=2) + "\n"
            _write(out / f"{mode}-memory-{number}.predictions.json", text)
    _write(out / "report.json", json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    _write(out / "README.md", render_agent(report))
    print(
        f"wrote reports to {out}; spent now US$ {client.budget.run_spent_usd:.4f}, "
        f"phase US$ {client.budget.total_spent_usd:.4f}"
    )
    return 0


def _gate_agent(args: argparse.Namespace, repeats: int) -> Score:
    frozen = json.loads(args.agent_config.read_text(encoding="utf-8"))
    pairs = {s.name: load_pair(args.datasets, s) for s in PAIRS if s.split == "agent"}
    school, exam = pairs[frozen["teach"]], pairs[frozen["measure"]]
    settings = CallSettings()
    client = make_client(
        sender_for(settings.provider, offline=args.offline, accept_data_use=args.accept_data_use),
        settings,
        args.agent_root / "cache",
        _budget(args, args.agent_root),
    )
    memory = teach(school, map_once(client, school, (), "teach"))
    scores = []
    for number in range(1, repeats + 1):
        client.settings = replace(settings, repeat=number)
        run = map_once(client, exam, memory, "with-memory")
        decision = run.entry["decision"]
        scores.append(
            Score((len(run.right), len(exam.gold.mappings)), (decision["hits"], decision["total"]))
        )
    return Score.total(scores)


def _gate(args: argparse.Namespace, calibration: Calibration) -> int:
    minimums = json.loads(args.gate_config.read_text(encoding="utf-8"))
    suites: dict[str, Callable[[int], Score]] = {
        "dev": lambda repeats: _gate_dev(args, calibration, repeats),
        "agent-with-memory": lambda repeats: _gate_agent(args, repeats),
    }
    verdicts: list[Verdict] = []
    for name, measure in suites.items():
        minimum = minimums[name]
        try:
            verdicts += judge(name, measure(minimum["repeats"]), minimum)
        except NoAnswerError as exc:
            verdicts.append(missing(name, str(exc)))
    print(render(verdicts))
    return 0 if all(v.passed for v in verdicts) else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="structa-eval")
    parser.add_argument(
        "command", choices=["calibrate", "baseline", "llm", "delivery", "agent", "gate", "attacks"]
    )
    parser.add_argument("--datasets", type=Path, default=Path("datasets"))
    parser.add_argument("--config", type=Path, default=Path("evals/configs/baseline.json"))
    parser.add_argument("--out", type=Path, default=Path("evals/reports/baseline"))
    parser.add_argument("--system", choices=["pipeline", "single"], default="single")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    add_model_options(parser)
    parser.add_argument("--repeat", type=int, choices=range(1, 6), default=1, help="dev only")
    add_call_options(parser)
    parser.add_argument("--run-cap", type=float, default=2.0, help="US$ per run")
    parser.add_argument("--phase-cap", type=float, default=5.0, help="US$ in the ledger")
    parser.add_argument("--reports", type=Path, default=Path("evals/reports"))
    parser.add_argument("--llm-root", type=Path, default=LLM_ROOT)
    parser.add_argument("--agent-root", type=Path, default=Path("evals/llm-agent"))
    parser.add_argument("--attack-root", type=Path, default=Path("evals/llm-attacks"))
    parser.add_argument("--agent-config", type=Path, default=Path("evals/configs/agent.json"))
    parser.add_argument("--gate-config", type=Path, default=Path("evals/configs/gate.json"))
    args = parser.parse_args(argv)
    root: Path = args.datasets
    config: Path = args.config

    if args.command == "delivery":
        return _delivery(args)
    if args.command == "agent":
        try:
            return _agent(args)
        except (ProviderError, BudgetExceededError) as exc:
            raise SystemExit(f"stopped: {exc}") from None

    if args.command == "calibrate":
        dev = []
        for spec in MAPPER_PAIRS:
            if spec.split != "dev":
                continue  # The test split is never loaded for calibration.
            loaded = load_pair(root, spec)
            dev.append((loaded.gold, score_pairs(loaded.source, loaded.target)))
        result = calibrate(dev)
        _write(config, result.to_json())
        print(f"wrote {config}: {result.params}, accept at {result.accept_threshold}")
        return 0

    if not config.exists():
        raise SystemExit(f"no calibration at {config}; run `structa-eval calibrate` first")
    calibration = Calibration.from_json(config.read_text(encoding="utf-8"))
    measures = {"llm": _llm, "gate": _gate, "attacks": _attacks}
    if args.command in measures:
        try:
            return measures[args.command](args, calibration)
        except (ProviderError, BudgetExceededError) as exc:
            raise SystemExit(f"stopped: {exc}") from None

    out: Path = args.out
    reports: list[Report] = []
    for spec in MAPPER_PAIRS:
        started = time.perf_counter()
        loaded = load_pair(root, spec)
        predictions = predict(
            loaded.source,
            loaded.target,
            calibration.params,
            pair=spec.name,
            split=loaded.gold.split,
        )
        report = build_report(predictions, loaded.gold, calibration.accept_threshold)
        if any(r["split"] == report["split"] for r in reports):
            raise SystemExit(f"more than one pair in split {report['split']}; reports would clash")
        _write(out / f"{spec.split}.predictions.json", predictions.model_dump_json(indent=2) + "\n")
        _write(out / f"{spec.split}.json", json.dumps(report, indent=2, ensure_ascii=False) + "\n")
        reports.append(report)
        elapsed = time.perf_counter() - started
        accuracy = report["overall"]["accuracy"]
        print(
            f"{spec.split}/{spec.name}: accuracy {accuracy['hits']}/{accuracy['total']} "
            f"in {elapsed:.2f}s, 0 LLM calls",
            file=sys.stderr,
        )
    _write(out / "README.md", render_markdown(reports))
    print(f"wrote reports to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
