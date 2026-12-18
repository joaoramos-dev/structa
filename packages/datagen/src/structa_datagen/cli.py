"""Command line: structa-datagen {generate,verify,lock,review} [--root DIR]."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from structa_datagen import dataset
from structa_datagen.pairs import PAIRS


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="structa-datagen")
    parser.add_argument(
        "command",
        choices=["generate", "verify", "lock", "review"],
        help="generate data and schemas; verify gold standards; lock the test split; "
        "write review sheets",
    )
    parser.add_argument("--root", type=Path, default=Path("datasets"))
    args = parser.parse_args(argv)
    root: Path = args.root

    if args.command == "generate":
        for pair in PAIRS:
            dataset.write_pair(root, pair)
            print(f"generated {pair.split}/{pair.name}")
        return 0

    if args.command == "lock":
        dataset.write_lock(root)
        print(f"wrote {root / 'test.lock'}")
        return 0

    if args.command == "review":
        for pair in PAIRS:
            dataset.write_review_sheet(root, pair)
            print(f"wrote review sheet for {pair.split}/{pair.name}")
        return 0

    failed = False
    for pair in PAIRS:
        loaded = dataset.load_pair(root, pair)
        problems = dataset.verify_pair(loaded, pair.split)
        status = "FAIL" if problems else "ok"
        print(f"[{status}] {pair.split}/{pair.name}: {dataset.summarize(loaded.gold)}")
        for problem in problems:
            print(f"  - {problem}")
        failed = failed or bool(problems)
    for problem in dataset.check_lock(root):
        print(f"[FAIL] {problem}")
        failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
