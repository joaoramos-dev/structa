from decimal import Decimal
from pathlib import Path

import pytest

from structa_core.etl_sql import RejectCode
from structa_core.migration import ColumnRule, MigrationSpec, TableRule
from structa_core.schema import Column, ColumnType, Table
from structa_migrate.cli import main
from structa_migrate.report import REASONS, rejects_csv, render_report
from structa_migrate.runner import MigrationError, Outcome, Reconciliation, Reject, read_table

DEV = Path(__file__).parents[3] / "datasets" / "dev" / "loja_a__plataforma_x"
TABLE = Table(
    name="T",
    columns=(Column(name="A", type=ColumnType.TEXT), Column(name="B", type=ColumnType.TEXT)),
)


def _read(tmp_path: Path, content: bytes) -> object:
    path = tmp_path / "T.csv"
    path.write_bytes(content)
    return read_table(path, TABLE)


def test_empty_cells_are_null(tmp_path: Path) -> None:
    assert _read(tmp_path, b'A,B\n1,\n"",x\n') == [("1", None), (None, "x")]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"B,A\n1,2\n", "header"),
        (b"", "header"),
        (b"A,B\n1\n", "line 2: 1 cells"),
        (b"A,B\n1,2,3\n", "line 2: 3 cells"),
        (b"A,B\n\xff,2\n", "UTF-8"),
        (b'A,B\n"1,2\n', "CSV"),
    ],
)
def test_malformed_files_are_refused(tmp_path: Path, content: bytes, message: str) -> None:
    with pytest.raises(MigrationError, match=message):
        _read(tmp_path, content)


def test_missing_files_are_refused(tmp_path: Path) -> None:
    with pytest.raises(MigrationError, match="not found"):
        read_table(tmp_path / "T.csv", TABLE)


def test_report_explains_rejected_rows_without_showing_their_values() -> None:
    rule = TableRule(target="t", source="T", columns=(ColumnRule(target="a", sources=("A",)),))
    spec = MigrationSpec(source_system="old", target_system="new", tables=(rule,))
    outcome = Outcome(
        committed=False,
        rejects=(Reject("T", 2, "77", "t", "a", "unmapped_code"),),
        reconciliation=(Reconciliation("t", "rows", None, Decimal(3), Decimal(2), Decimal(1)),),
    )

    report = render_report(spec, outcome)

    assert "nada foi gravado" in report
    assert "| T | t | 3 | 2 | 1 |" in report
    assert "| t.a | código sem tradução (`unmapped_code`) | 1 |" in report
    assert rejects_csv(outcome).splitlines()[1] == "T,2,77,t,a,unmapped_code"


def test_every_code_has_an_explanation() -> None:
    assert set(REASONS) == set(RejectCode)


def test_cli_writes_the_specification_and_the_script(tmp_path: Path) -> None:
    assert main(["spec", str(DEV), "--out", str(tmp_path)]) == 0
    spec = str(tmp_path / "spec.yaml")
    assert main(["generate", str(DEV), "--spec", spec, "--out", str(tmp_path)]) == 0

    assert "COMMIT;" in (tmp_path / "migration.sql").read_text(encoding="utf-8")


def test_cli_reports_errors_without_a_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    main(["spec", str(DEV), "--out", str(tmp_path)])

    code = main(["simulate", str(DEV), "--spec", str(tmp_path / "spec.yaml")])

    assert code == 1
    assert "DATABASE_URL is not set" in capsys.readouterr().err
