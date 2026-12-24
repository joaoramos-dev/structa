import pytest

from structa_core.profile import MAX_SAMPLES, MAX_SHAPE_LENGTH, mask_value, profile_column
from structa_core.schema import ColumnType


@pytest.mark.parametrize(
    ("value", "masked"),
    [
        ("Maria Silva", "Xxxxx Xxxxx"),
        ("maria.silva@exemplo.com", "xxxxx.xxxxx@xxxxxxx.xxx"),
        ("(11) 98765-4321", "(99) 99999-9999"),
        ("2024-01-15", "9999-99-99"),
        ("19.99", "99.99"),
        ("São Paulo", "Xxx Xxxxx"),
        ("", ""),
    ],
)
def test_mask_value_keeps_the_shape_only(value: str, masked: str) -> None:
    assert mask_value(value) == masked


def test_profile_counts_nulls_and_finds_the_common_pattern() -> None:
    values = ["2024-01-15", "2023-12-01", None, "2024-02-29", None]
    profile = profile_column(values, ColumnType.TEXT)
    assert profile.null_rate == 0.4
    assert profile.pattern == "9999-99-99"
    assert profile.samples == ("9999-99-99",)
    assert not profile.categorical


def test_low_cardinality_short_codes_are_kept_as_they_are() -> None:
    values = ["Y", "N", "Y", "Y", "N"] * 10
    profile = profile_column(values, ColumnType.TEXT)
    assert profile.categorical
    assert profile.samples == ("N", "Y")
    assert profile.distinct == 2


def test_free_text_is_masked_even_when_repeated() -> None:
    values = ["ana@x.com", "bia@y.com", "caio@z.com"] * 5 + [f"p{i}@w.com" for i in range(20)]
    profile = profile_column(values, ColumnType.TEXT)
    assert not profile.categorical
    assert profile.samples
    assert len(profile.samples) <= MAX_SAMPLES
    for sample in profile.samples:
        assert set(sample) <= set("xX9@.")


def test_profile_of_an_empty_column() -> None:
    profile = profile_column([None, None], ColumnType.INTEGER)
    assert profile.null_rate == 1.0
    assert profile.samples == ()
    assert profile.pattern is None


def test_samples_are_deterministic_and_independent_of_row_order() -> None:
    values = ["b9", "a1", "c3", "a1"]
    assert profile_column(values, ColumnType.TEXT) == profile_column(
        list(reversed(values)), ColumnType.TEXT
    )


def test_every_code_is_shown_because_the_mapping_must_list_them_all() -> None:
    codes = [f"C{n}" for n in range(8)]
    assert profile_column(codes * 3, ColumnType.TEXT).samples == tuple(codes)


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        (["03/18/2022", "11/02/2021"], (11, 18)),
        (["18/03/2022", "2/11/2021", None], (18, 11)),
        (["2022-03-18"], None),
        (["18/03/2022", "unknown"], None),
        (["12345678901"], None),
        ([None], None),
    ],
)
def test_date_parts_show_whether_day_or_month_comes_first(
    values: list[str | None], expected: tuple[int, int] | None
) -> None:
    assert profile_column(values, ColumnType.TEXT).date_parts_max == expected


def test_coarse_profiles_of_different_rows_look_the_same() -> None:
    some = ["Ana Lima", "Roberto Dias", "Eva Reis", "Caio Prado"]
    others = ["Beatriz Rocha", "Rui Melo", "Marina Souza", "Leo Paz"]

    profile = profile_column(some, ColumnType.TEXT, coarse=True)

    assert profile.samples == ("Xx Xx",)
    assert profile == profile_column(others, ColumnType.TEXT, coarse=True)


def test_coarse_profiles_keep_fixed_formats_and_codes() -> None:
    dates = profile_column(["2024-01-15", "2023-12-01"], ColumnType.DATE, coarse=True)
    assert dates.samples == ("9999-99-99",)
    codes = profile_column(["true", "false"] * 5, ColumnType.BOOLEAN, coarse=True)
    assert codes.samples == ("false", "true")


@pytest.mark.parametrize(
    "values",
    [
        ["39053344705", "11144477735"],  # CPF
        ["Ana Souza", "Bia Lima"],
        ["11987654321", "21912345678"],  # phone
        ["98765-4321", "91234-5678"],
        ["5200.00", "8100.00"],
        ["1990-02-01", "1985-07-13"],
        ["01/02/90", "13/07/85"],
        ["1/2/90", "3/7/85"],
        ["123.456.789", "987.654.321"],
        ["a@b.co", "c@d.co"],
        ["Y\u202e", "N\u200b"],
    ],
)
def test_repeated_personal_data_is_never_taken_for_codes(values: list[str]) -> None:
    profile = profile_column(values * 6, ColumnType.TEXT)
    assert not profile.categorical
    assert not set(profile.samples) & set(values)


def test_one_value_that_is_not_a_code_hides_the_whole_column() -> None:
    profile = profile_column(["Y", "N", "39053344705"] * 4, ColumnType.TEXT)
    assert profile.samples == ("99999999999", "X")


def test_dates_are_never_shown_even_when_they_look_like_codes() -> None:
    for type_ in (ColumnType.DATE, ColumnType.TIMESTAMP):
        assert not profile_column(["A1", "B2"] * 5, type_).categorical


def test_a_sensitive_column_is_always_masked() -> None:
    profile = profile_column(["Ana", "Bia"] * 5, ColumnType.TEXT, sensitive=True)
    assert not profile.categorical
    assert profile.samples == ("Xxx",)


def test_masks_carry_no_invisible_characters_and_no_unusual_letters_or_digits() -> None:
    assert mask_value("a\u202eb\x1b[31m\u200b") == "xx[99x"
    assert mask_value("a\nb\tc") == "x x x"
    assert mask_value("Ⅷ½") == "99"
    assert mask_value("Sa\u0303o") == "Xxxx"


def test_long_values_give_short_masks() -> None:
    profile = profile_column(["a" * 5000, "b" * 6000], ColumnType.TEXT)
    assert max(len(s) for s in profile.samples) <= MAX_SHAPE_LENGTH
    assert profile.pattern is not None
    assert len(profile.pattern) <= MAX_SHAPE_LENGTH
