import pytest

from structa_core.profile import MAX_SAMPLES, mask_value, profile_column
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
