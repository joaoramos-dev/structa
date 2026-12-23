"""Write, load, verify, lock and summarize the datasets on disk."""

from __future__ import annotations

import hashlib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from structa_core.consistency import check_consistency, parse_csv, to_csv
from structa_core.gold import Category, GoldStandard, check_minimums, load_gold, validate_against
from structa_core.schema import Schema
from structa_core.transforms import MapValues, Transform, Value
from structa_datagen.spec import PairSpec
from structa_datagen.world import generate_world

# Minimum source columns per category and tag in the test split (ADR 0003).
TEST_MINIMUMS: dict[Category, int] = {
    Category.NO_MATCH: 12,
    Category.SPLIT: 5,
    Category.MERGE: 5,
}
TEST_TAG_MINIMUMS: dict[str, int] = {"units": 8, "decoy": 10}

Rows = dict[str, list[dict[str, Value]]]


def pair_dir(root: Path, pair: PairSpec) -> Path:
    return root / pair.split / pair.name


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def write_pair(root: Path, pair: PairSpec) -> None:
    world = generate_world(pair.seed, **pair.sizes)
    base = pair_dir(root, pair)
    for side, system in (("source", pair.source), ("target", pair.target)):
        _write(base / f"{side}.schema.json", system.schema().model_dump_json(indent=2) + "\n")
        for table in system.tables:
            columns = [c.name for c in table.columns]
            _write(base / side / f"{table.name}.csv", to_csv(columns, table.rows(world)))


@dataclass
class LoadedPair:
    source: Schema
    target: Schema
    gold: GoldStandard
    source_rows: Rows
    target_rows: Rows


def _read_rows(directory: Path) -> Rows:
    return {
        p.stem: parse_csv(p.read_text(encoding="utf-8")) for p in sorted(directory.glob("*.csv"))
    }


def load_pair(root: Path, pair: PairSpec) -> LoadedPair:
    base = pair_dir(root, pair)
    return LoadedPair(
        source=Schema.model_validate_json(
            (base / "source.schema.json").read_text(encoding="utf-8")
        ),
        target=Schema.model_validate_json(
            (base / "target.schema.json").read_text(encoding="utf-8")
        ),
        gold=load_gold((base / "gold.yaml").read_text(encoding="utf-8")),
        source_rows=_read_rows(base / "source"),
        target_rows=_read_rows(base / "target"),
    )


def verify_pair(loaded: LoadedPair, split: str) -> list[str]:
    problems = validate_against(loaded.gold, loaded.source, loaded.target)
    if loaded.gold.split.value != split:
        problems.append(f"gold says split {loaded.gold.split.value}, pair is {split}")
    report = check_consistency(loaded.gold, loaded.target, loaded.source_rows, loaded.target_rows)
    problems.extend(report.problems)
    if split == "test":
        problems.extend(check_minimums(loaded.gold, TEST_MINIMUMS, TEST_TAG_MINIMUMS))
    return problems


def summarize(gold: GoldStandard) -> str:
    categories = Counter(c.value for c in gold.source_categories().values())
    difficulty = Counter(d.value for d in gold.source_difficulty().values())
    tags = Counter(t for ts in gold.source_tags().values() for t in ts)
    total = sum(categories.values())

    def line(counter: Counter[str]) -> str:
        return ", ".join(f"{k} {v}" for k, v in sorted(counter.items()))

    return (
        f"{total} source columns | categories: {line(categories)} | "
        f"difficulty: {line(difficulty)} | tags: {line(tags)}"
    )


def lock_text(root: Path) -> str:
    """Checksums of every file in the test split, one per line."""
    test_root = root / "test"
    lines = []
    for path in sorted(p for p in test_root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        if rel.endswith("REVIEW_SHEET.md"):
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {rel}")
    return "\n".join(lines) + "\n" if lines else ""


def write_lock(root: Path) -> None:
    _write(root / "test.lock", lock_text(root))


def check_lock(root: Path) -> list[str]:
    lock = root / "test.lock"
    current = lock_text(root)
    if not lock.exists():
        return ["datasets/test.lock is missing; run `structa-datagen lock`"] if current else []
    if lock.read_text(encoding="utf-8") != current:
        return [
            "test split changed without updating test.lock. If the change is intended, "
            "run `structa-datagen lock` and commit it explicitly (see ADR 0003)."
        ]
    return []


def _cell(text: object) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _step(transform: Transform, split: str) -> str:
    # The agent pairs hinge on what each code means, so the reviewer must see it.
    if split == "agent" and isinstance(transform, MapValues):
        codes = ", ".join(f"{code}={value}" for code, value in transform.mapping.items())
        return f"{transform.kind}: {codes}"
    return transform.kind


def review_sheet(pair: PairSpec, loaded: LoadedPair) -> str:
    gold = loaded.gold
    categories = gold.source_categories()
    difficulty = gold.source_difficulty()
    tags = gold.source_tags()
    by_source: dict[str, list[str]] = {}
    for mapping in gold.mappings:
        steps = ", ".join(_step(t, pair.split) for t in mapping.transforms) or "identity"
        for source in mapping.sources:
            by_source.setdefault(str(source), []).append(f"`{mapping.target}` ({steps})")
    notes = {str(m.target): m.note for m in gold.mappings if m.note}
    notes.update({str(n.source): n.note for n in gold.no_match if n.note})

    out = [
        f"# Ficha de revisão: {pair.name} ({pair.split})",
        "",
        "Gerada por `structa-datagen review`. Marque **OK** ou descreva a correção na última "
        "coluna e registre a revisão em `datasets/REVIEW.md`.",
        "",
        f"Resumo: {summarize(gold)}",
        "",
        "| # | Origem | Amostras | Destino (transformações) | Categoria | Dificuldade "
        "| Etiquetas | Nota | Revisão |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for number, ref in enumerate(loaded.source.column_refs(), start=1):
        rows = loaded.source_rows.get(ref.table, [])
        samples: list[str] = []
        for row in rows:
            value = row.get(ref.column)
            if value is not None and value not in samples:
                samples.append(value)
            if len(samples) == 3:
                break
        targets = by_source.get(str(ref), ["(sem par)"])
        target_notes = [
            notes[t.split("`")[1]] for t in targets if "`" in t and t.split("`")[1] in notes
        ]
        document = loaded.source.table(ref.table).column(ref.column).description
        note = notes.get(str(ref)) or " ".join(target_notes)
        cells = [
            str(number),
            f"`{ref}`" + (f"<br>{document}" if document else ""),
            " · ".join(f"`{s}`" for s in samples) or "(vazio)",
            "<br>".join(targets),
            categories[ref].value,
            difficulty[ref].value,
            ", ".join(sorted(tags.get(ref, frozenset()))),
            note,
            "",
        ]
        out.append("| " + " | ".join(_cell(c) for c in cells) + " |")
    defaults = ", ".join(f"`{d.target}`" for d in gold.target_defaults)
    if defaults:
        out += ["", f"Destinos preenchidos com valor fixo: {defaults}."]
    return "\n".join(out) + "\n"


def write_review_sheet(root: Path, pair: PairSpec) -> None:
    loaded = load_pair(root, pair)
    _write(pair_dir(root, pair) / "REVIEW_SHEET.md", review_sheet(pair, loaded))
