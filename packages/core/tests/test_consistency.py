from structa_core.consistency import check_consistency, parse_csv, to_csv
from structa_core.gold import load_gold
from structa_core.schema import Column, ColumnType, Schema, Table

SOURCE = Schema(
    system="legacy",
    tables=(
        Table(
            name="CUST",
            columns=(
                Column(name="ID", type=ColumnType.INTEGER),
                Column(name="FST", type=ColumnType.TEXT),
                Column(name="LST", type=ColumnType.TEXT),
                Column(name="BAL_CENTS", type=ColumnType.INTEGER),
                Column(name="ACT", type=ColumnType.TEXT),
            ),
        ),
    ),
)
TARGET = Schema(
    system="modern",
    tables=(
        Table(
            name="customers",
            columns=(
                Column(name="id", type=ColumnType.INTEGER),
                Column(name="full_name", type=ColumnType.TEXT),
                Column(name="balance", type=ColumnType.DECIMAL),
                Column(name="active", type=ColumnType.BOOLEAN),
                Column(name="currency", type=ColumnType.TEXT),
            ),
        ),
    ),
)
GOLD = load_gold(
    """
pair: legacy__modern
split: dev
source_system: legacy
target_system: modern
mappings:
  - {target: customers.id, sources: [CUST.ID], difficulty: easy}
  - target: customers.full_name
    sources: [CUST.FST, CUST.LST]
    transforms: [{kind: concat}]
    difficulty: medium
  - target: customers.balance
    sources: [CUST.BAL_CENTS]
    transforms: [{kind: scale, factor: "0.01"}]
    difficulty: medium
  - target: customers.active
    sources: [CUST.ACT]
    transforms: [{kind: map_values, mapping: {S: "true", N: "false"}}]
    difficulty: medium
target_defaults:
  - target: customers.currency
    transforms: [{kind: default, value: BRL}]
"""
)

SOURCE_CSV = {"CUST": "ID,FST,LST,BAL_CENTS,ACT\n1,Ana,Lima,1999,S\n2,Rui,,500,N\n"}
TARGET_CSV = {
    "customers": "id,full_name,balance,active,currency\n"
    "1,Ana Lima,19.99,true,BRL\n2,Rui,5.00,false,BRL\n"
}


def _rows(tables: dict[str, str]) -> dict[str, list[dict[str, str | None]]]:
    return {name: parse_csv(text) for name, text in tables.items()}


def test_parse_csv_turns_empty_cells_into_null() -> None:
    assert parse_csv("a,b\n1,\n") == [{"a": "1", "b": None}]


def test_to_csv_round_trips() -> None:
    rows: list[dict[str, str | None]] = [{"a": "1", "b": None}, {"a": "x,y", "b": "z"}]

    assert parse_csv(to_csv(["a", "b"], rows)) == rows


def test_consistent_data_passes() -> None:
    report = check_consistency(GOLD, TARGET, _rows(SOURCE_CSV), _rows(TARGET_CSV))

    assert report.ok, report.problems
    assert report.cells_checked == 10


def test_wrong_value_is_reported_with_row_and_values() -> None:
    target = dict(TARGET_CSV)
    target["customers"] = target["customers"].replace("19.99", "1999")

    report = check_consistency(GOLD, TARGET, _rows(SOURCE_CSV), _rows(target))

    assert report.problems == [
        "customers.balance row 0: expected '19.99', found '1999'",
    ]


def test_wrong_default_is_reported() -> None:
    target = dict(TARGET_CSV)
    target["customers"] = target["customers"].replace("false,BRL", "false,USD")

    report = check_consistency(GOLD, TARGET, _rows(SOURCE_CSV), _rows(target))

    assert report.problems == ["customers.currency row 1: expected 'BRL', found 'USD'"]


def test_transform_error_is_reported_not_raised() -> None:
    source = {"CUST": SOURCE_CSV["CUST"].replace(",S\n", ",X\n")}

    report = check_consistency(GOLD, TARGET, _rows(source), _rows(TARGET_CSV))

    assert report.problems == ["customers.active row 0: no mapping for code 'X'"]


def test_row_count_mismatch_is_reported_once_per_mapping() -> None:
    source = {"CUST": SOURCE_CSV["CUST"] + "3,Eva,Reis,0,S\n"}

    report = check_consistency(GOLD, TARGET, _rows(source), _rows(TARGET_CSV))

    assert "customers.id: CUST has 3 rows, customers has 2" in report.problems
    assert len([p for p in report.problems if "rows" in p]) == 4


def test_missing_table_is_reported() -> None:
    report = check_consistency(GOLD, TARGET, {}, _rows(TARGET_CSV))

    assert "customers.id: no data for source table CUST" in report.problems


def test_problems_per_column_are_capped() -> None:
    many_source = "ID,FST,LST,BAL_CENTS,ACT\n" + "".join(f"{i},A,B,100,S\n" for i in range(20))
    many_target = "id,full_name,balance,active,currency\n" + "".join(
        f"{i},A B,9.99,true,BRL\n" for i in range(20)
    )

    report = check_consistency(
        GOLD,
        TARGET,
        _rows({"CUST": many_source}),
        _rows({"customers": many_target}),
        max_problems_per_column=3,
    )

    balance = [p for p in report.problems if p.startswith("customers.balance")]
    assert len(balance) == 4
    assert balance[-1] == "customers.balance: 17 more mismatches not shown"
