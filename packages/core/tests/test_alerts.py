from structa_core.alerts import AlertCode, check_mappings
from structa_core.prediction import ProposedMapping
from structa_core.schema import Column, ColumnRef, ColumnType, Schema, Table
from structa_core.transforms import Identity, MapValues, Transform

SOURCE = "T"
STATUS, NAME = ColumnRef.parse("sales.status"), ColumnRef.parse("sales.name")
TARGET = Schema(
    system="new",
    tables=(
        Table(
            name="sales",
            columns=(
                Column(name="status", type=ColumnType.TEXT),
                Column(name="name", type=ColumnType.TEXT),
            ),
        ),
    ),
)
IN_USE = {
    "sales": [{"status": s, "name": f"Person {i}"} for i, s in enumerate(["paid", "sent"] * 5)]
}
SCHEMA = Schema(
    system="old",
    tables=(
        Table(
            name=SOURCE,
            columns=tuple(Column(name=n, type=ColumnType.TEXT) for n in ("ST", "NM", "NIL")),
        ),
    ),
)
ROWS = {
    SOURCE: [{"ST": c, "NM": f"Someone {i}", "NIL": None} for i, c in enumerate(["1", "2"] * 5)]
}


def mapping(target: ColumnRef, column: str, *steps: Transform) -> ProposedMapping:
    source = ColumnRef(table=SOURCE, column=column)
    return ProposedMapping(target=target, sources=(source,), transforms=steps, confidence=1)


def check(*mappings: ProposedMapping) -> dict[tuple[str, str], tuple[int, tuple[str, ...]]]:
    filled = {m.target for m in mappings}
    alerts = check_mappings(mappings, filled, SCHEMA, ROWS, TARGET, IN_USE)
    return {(str(a.target), a.code.value): (a.count, a.values) for a in alerts}


GOOD_NAME = mapping(NAME, "NM")


def test_a_right_mapping_raises_nothing() -> None:
    right = mapping(STATUS, "ST", MapValues(mapping={"1": "paid", "2": "sent"}))
    assert check(right, GOOD_NAME) == {}


def test_exchanged_meanings_raise_nothing_because_every_value_is_valid() -> None:
    exchanged = mapping(STATUS, "ST", MapValues(mapping={"1": "sent", "2": "paid"}))
    assert check(exchanged, GOOD_NAME) == {}


def test_a_code_without_translation_is_named() -> None:
    partial = mapping(STATUS, "ST", MapValues(mapping={"1": "paid"}))
    assert check(partial, GOOD_NAME) == {("sales.status", "untranslated_code"): (5, ("2",))}


def test_a_code_copied_as_it_is_falls_outside_the_target_codes() -> None:
    copied = mapping(STATUS, "ST", Identity())
    assert check(copied, GOOD_NAME) == {("sales.status", "outside_target_codes"): (10, ("1", "2"))}


def test_free_text_never_shows_up_in_an_alert() -> None:
    wrong = mapping(STATUS, "NM")
    assert check(wrong, GOOD_NAME) == {("sales.status", "outside_target_codes"): (10, ())}
    names = mapping(NAME, "NM", MapValues(mapping={"a": "b"}))
    assert check(names)[("sales.name", "untranslated_code")] == (10, ())


def test_empty_and_missing_columns_are_reported() -> None:
    assert check(mapping(STATUS, "NIL")) == {
        ("sales.status", "empty_column"): (10, ()),
        ("sales.name", "not_filled"): (0, ()),
    }


def test_a_target_column_empty_today_is_not_a_problem() -> None:
    unused = {"sales": [{"status": None, "name": "x"}] * 4}
    alerts = check_mappings(
        [mapping(STATUS, "NIL"), GOOD_NAME], {STATUS, NAME}, SCHEMA, ROWS, TARGET, unused
    )
    assert [a for a in alerts if a.code is AlertCode.EMPTY_COLUMN] == []
