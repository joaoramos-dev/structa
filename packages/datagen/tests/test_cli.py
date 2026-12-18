import shutil
from pathlib import Path

import pytest

from structa_datagen.cli import main
from structa_datagen.pairs import PAIRS

REPO_DATASETS = Path(__file__).resolve().parents[3] / "datasets"


def _snapshot(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()
    }


def _generate_with_gold(root: Path) -> None:
    assert main(["generate", "--root", str(root)]) == 0
    for pair in PAIRS:
        gold = REPO_DATASETS / pair.split / pair.name / "gold.yaml"
        shutil.copyfile(gold, root / pair.split / pair.name / "gold.yaml")


def test_generate_is_byte_for_byte_reproducible(tmp_path: Path) -> None:
    main(["generate", "--root", str(tmp_path / "a")])
    main(["generate", "--root", str(tmp_path / "b")])

    assert _snapshot(tmp_path / "a") == _snapshot(tmp_path / "b")


def test_generated_files_use_lf_line_endings(tmp_path: Path) -> None:
    main(["generate", "--root", str(tmp_path)])

    assert not [n for n, data in _snapshot(tmp_path).items() if b"\r\n" in data]


def test_committed_gold_standards_verify_against_generated_data(tmp_path: Path) -> None:
    _generate_with_gold(tmp_path)
    main(["lock", "--root", str(tmp_path)])

    assert main(["verify", "--root", str(tmp_path)]) == 0


def test_verify_fails_when_gold_is_wrong(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _generate_with_gold(tmp_path)
    main(["lock", "--root", str(tmp_path)])
    pair = PAIRS[0]
    gold = tmp_path / pair.split / pair.name / "gold.yaml"
    gold.write_bytes(gold.read_bytes().replace(b'factor: "2.54"', b'factor: "2.5"', 1))

    assert main(["verify", "--root", str(tmp_path)]) == 1
    assert "expected" in capsys.readouterr().out


def test_verify_fails_when_test_split_changes_without_relocking(tmp_path: Path) -> None:
    _generate_with_gold(tmp_path)
    main(["lock", "--root", str(tmp_path)])
    tests = [p for p in PAIRS if p.split == "test"]
    if not tests:
        pytest.skip("no test pair yet")
    csv_file = next((tmp_path / "test" / tests[0].name / "source").glob("*.csv"))
    csv_file.write_bytes(csv_file.read_bytes() + b"")
    csv_file.write_bytes(csv_file.read_bytes().replace(b"\n", b"\n ", 1))

    assert main(["verify", "--root", str(tmp_path)]) == 1


def test_review_sheet_lists_every_source_column(tmp_path: Path) -> None:
    _generate_with_gold(tmp_path)

    assert main(["review", "--root", str(tmp_path)]) == 0
    pair = PAIRS[0]
    sheet = (tmp_path / pair.split / pair.name / "REVIEW_SHEET.md").read_text(encoding="utf-8")
    for ref in pair.source.schema().column_refs():
        assert f"`{ref}`" in sheet
