"""Command line: structa-eval {calibrate,baseline}.

calibrate  choose the baseline's weights and thresholds on dev; write the config
baseline   run the calibrated baseline on every split; write the reports
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from structa_core.baseline import predict, score_pairs
from structa_datagen.dataset import load_pair
from structa_datagen.pairs import PAIRS
from structa_evals.calibrate import Calibration, calibrate
from structa_evals.report import Report, build_report, render_markdown


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="structa-eval")
    parser.add_argument("command", choices=["calibrate", "baseline"])
    parser.add_argument("--datasets", type=Path, default=Path("datasets"))
    parser.add_argument("--config", type=Path, default=Path("evals/configs/baseline.json"))
    parser.add_argument("--out", type=Path, default=Path("evals/reports/baseline"))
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
