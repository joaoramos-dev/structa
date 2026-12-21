"""Command line: structa-eval {calibrate,baseline,llm}.

calibrate  choose the baseline's weights and thresholds on dev; write the config
baseline   run the calibrated baseline on every split; write the reports
llm        run an LLM mapper on one split (dev calibrates, test reuses); write the reports.
           Calls are paid unless answered from the committed cache; --offline never calls.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from structa_core.baseline import predict, score_pairs
from structa_core.prompt import PROMPT_VERSION
from structa_datagen.dataset import load_pair
from structa_datagen.pairs import PAIRS
from structa_evals.calibrate import Calibration, calibrate, choose_accept_threshold
from structa_evals.llm_run import DEV_OFFER, run_llm
from structa_evals.metrics import outcomes
from structa_evals.report import Report, build_report, render_markdown
from structa_evals.specs import candidate_coverage, spec_metrics
from structa_llm.budget import Budget
from structa_llm.cache import ResponseCache
from structa_llm.client import CallSettings, MappingClient, RawResult, Sender, anthropic_sender

LLM_ROOT = Path("evals/llm")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def _load_api_key(env_file: Path) -> None:
    """Read ANTHROPIC_API_KEY from a local, gitignored .env when the environment lacks it.

    Only that variable is read. With neither, the SDK falls back to `ant auth login`.
    """
    if os.environ.get("ANTHROPIC_API_KEY") or not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        name, sep, value = line.strip().partition("=")
        if sep and name.strip() == "ANTHROPIC_API_KEY" and value.strip():
            os.environ["ANTHROPIC_API_KEY"] = value.strip().strip('"').strip("'")
            return


def _offline(*, system: str, user: str, settings: CallSettings) -> RawResult:
    raise SystemExit("cache miss with --offline: this run needs paid API calls")


def _llm(args: argparse.Namespace, calibration: Calibration) -> int:
    system: str = args.system
    split: str = args.split
    settings = CallSettings(model=args.model, effort=args.effort)
    if not args.offline:
        _load_api_key(Path(".env"))
    sender: Sender = _offline if args.offline else anthropic_sender()
    client = MappingClient(
        sender=sender,
        cache=ResponseCache(args.llm_root / "cache"),
        budget=Budget(
            run_limit_usd=args.run_cap,
            phase_limit_usd=args.phase_cap,
            ledger=args.llm_root / "ledger.jsonl",
        ),
        settings=settings,
        prompt_version=PROMPT_VERSION,
    )
    frozen = {
        "system": system,
        "prompt_version": PROMPT_VERSION,
        "model": settings.model,
        "effort": settings.effort,
        "candidate_tables": DEV_OFFER.tables,
        "candidate_columns": DEV_OFFER.columns,
    }
    config: Path = Path("evals/configs") / f"llm-{system}.json"
    out: Path = Path("evals/reports") / f"llm-{system}"
    accept: float | None = None
    if split == "test":
        if not config.exists():
            raise SystemExit(f"no {config}; run the dev split first")
        stored = json.loads(config.read_text(encoding="utf-8"))
        changed = sorted(k for k, v in frozen.items() if stored.get(k) != v)
        if changed:
            raise SystemExit(f"settings differ from the frozen dev run in {changed}")
        accept = float(stored["accept_threshold"])

    runs = []
    for spec in PAIRS:
        if spec.split != split:
            continue
        loaded = load_pair(args.datasets, spec)
        started = time.perf_counter()
        result = run_llm(system, loaded, client, calibration.params, DEV_OFFER)  # type: ignore[arg-type]
        runs.append((spec, loaded, result))
        log = result.log
        print(
            f"{split}/{spec.name}: {log.calls} calls ({log.cached} cached), "
            f"US$ {log.usd:.4f} recorded, {time.perf_counter() - started:.1f}s; "
            f"spent this run US$ {client.budget.run_spent_usd:.4f}, "
            f"phase US$ {client.budget.phase_spent_usd:.4f}",
            file=sys.stderr,
        )

    if len(runs) != 1:
        raise SystemExit(f"expected one pair in split {split}, found {len(runs)}")
    if accept is None:
        decisions = [
            (o.confidence, o.correct)
            for _, loaded, result in runs
            for o in outcomes(result.predictions, loaded.gold, 1.0)
            if o.chosen
        ]
        accept = choose_accept_threshold(decisions)
        stored = {**frozen, "accept_threshold": accept, "pairs": [s.name for s, _, _ in runs]}
        _write(config, json.dumps(stored, indent=2) + "\n")

    for _, loaded, result in runs:
        specs = spec_metrics(result.predictions, loaded.gold, loaded.source_rows, loaded.target)
        coverage = (
            candidate_coverage(result.offered, loaded.gold).to_dict()
            if system == "pipeline"
            else None
        )
        specification = {
            "spec_accuracy": specs.spec_accuracy.to_dict(),
            "transform_accuracy": specs.transform_accuracy.to_dict(),
            "candidate_coverage": coverage,
            "issues": len(result.log.issues),
        }
        report = build_report(
            result.predictions,
            loaded.gold,
            accept,
            cost=result.log.to_dict(),
            specification=specification,
        )
        predictions_json = result.predictions.model_dump_json(indent=2) + "\n"
        _write(out / f"{split}.predictions.json", predictions_json)
        _write(out / f"{split}.json", json.dumps(report, indent=2, ensure_ascii=False) + "\n")
        if split == "dev":
            # Validation issues are listed for dev only, like errors.
            _write(out / "dev.issues.txt", "".join(f"{i}\n" for i in result.log.issues))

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
            adr="docs/adr/0005-mapeamento-com-llm.md",
            params_note="Parâmetros, congelados no desenvolvimento antes do teste",
        ),
    )
    print(f"wrote reports to {out}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="structa-eval")
    parser.add_argument("command", choices=["calibrate", "baseline", "llm"])
    parser.add_argument("--datasets", type=Path, default=Path("datasets"))
    parser.add_argument("--config", type=Path, default=Path("evals/configs/baseline.json"))
    parser.add_argument("--out", type=Path, default=Path("evals/reports/baseline"))
    parser.add_argument("--system", choices=["pipeline", "single"], default="pipeline")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--model", default="claude-opus-5-5")
    parser.add_argument(
        "--effort", choices=["low", "medium", "high", "xhigh", "max"], default="medium"
    )
    parser.add_argument("--run-cap", type=float, default=3.0, help="US$ per run")
    parser.add_argument("--phase-cap", type=float, default=30.0, help="US$ for the phase")
    parser.add_argument("--offline", action="store_true", help="answer only from the cache")
    parser.add_argument("--llm-root", type=Path, default=LLM_ROOT)
    args = parser.parse_args(argv)
    root: Path = args.datasets
    config: Path = args.config

    if args.command == "calibrate":
        dev = []
        for spec in PAIRS:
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
    if args.command == "llm":
        return _llm(args, calibration)

    out: Path = args.out
    reports: list[Report] = []
    for spec in PAIRS:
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
