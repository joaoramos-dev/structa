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
