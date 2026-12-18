from decimal import Decimal

import pytest
from pydantic import TypeAdapter

from structa_core.schema import ColumnType
from structa_core.transforms import (
    Cast,
    Concat,
    Default,
    Identity,
    MapValues,
    ParseDate,
    Scale,
    Split,
    Transform,
    TransformError,
    apply_pipeline,
    normalize,
)


class TestNormalize:
    @pytest.mark.parametrize(
        ("type_", "raw", "expected"),
        [
            (ColumnType.TEXT, " Ana ", " Ana "),
            (ColumnType.INTEGER, "007", "7"),
            (ColumnType.INTEGER, "42.0", "42"),
            (ColumnType.DECIMAL, "12.50", "12.5"),
            (ColumnType.DECIMAL, "100", "100"),
            (ColumnType.DECIMAL, "1E+2", "100"),
            (ColumnType.BOOLEAN, "TRUE", "true"),
            (ColumnType.BOOLEAN, "0", "false"),
            (ColumnType.DATE, "2024-01-05", "2024-01-05"),
            (ColumnType.TIMESTAMP, "2024-01-05T14:30", "2024-01-05T14:30:00"),
            (ColumnType.TIMESTAMP, "2024-01-05 14:30:00", "2024-01-05T14:30:00"),
        ],
    )
    def test_canonical_text(self, type_: ColumnType, raw: str, expected: str) -> None:
        assert normalize(raw, type_) == expected

    def test_null_stays_null(self) -> None:
        assert normalize(None, ColumnType.INTEGER) is None

    @pytest.mark.parametrize(
        ("type_", "raw"),
        [
            (ColumnType.INTEGER, "4.5"),
            (ColumnType.INTEGER, "abc"),
            (ColumnType.DECIMAL, "1,5"),
            (ColumnType.BOOLEAN, "S"),
            (ColumnType.DATE, "05/01/2024"),
        ],
    )
    def test_invalid_values_raise(self, type_: ColumnType, raw: str) -> None:
        with pytest.raises(TransformError):
            normalize(raw, type_)


class TestSingleSteps:
    def test_identity(self) -> None:
        assert apply_pipeline([Identity()], ["x"]) == "x"

    def test_empty_pipeline_is_identity(self) -> None:
        assert apply_pipeline([], ["x"]) == "x"

    def test_cast(self) -> None:
        assert apply_pipeline([Cast(to=ColumnType.INTEGER)], ["0042"]) == "42"

    def test_scale_converts_cents_to_currency(self) -> None:
        assert apply_pipeline([Scale(factor=Decimal("0.01"), ndigits=2)], ["1999"]) == "19.99"

    def test_scale_rounds_half_up(self) -> None:
        step = Scale(factor=Decimal("0.45359237"), ndigits=3)
        assert apply_pipeline([step], ["2.5"]) == "1.134"

    def test_map_values(self) -> None:
        step = MapValues(mapping={"S": "true", "N": "false"})
        assert apply_pipeline([step], ["S"]) == "true"

    def test_map_values_rejects_unknown_codes(self) -> None:
        with pytest.raises(TransformError, match="no mapping"):
            apply_pipeline([MapValues(mapping={"S": "true"})], ["X"])

    def test_parse_date(self) -> None:
        assert apply_pipeline([ParseDate(format="%d/%m/%Y")], ["05/01/2024"]) == "2024-01-05"

    def test_parse_date_to_timestamp(self) -> None:
        step = ParseDate(format="%Y%m%d %H%M", output="timestamp")
        assert apply_pipeline([step], ["20240105 1430"]) == "2024-01-05T14:30:00"

    def test_parse_date_rejects_wrong_format(self) -> None:
        with pytest.raises(TransformError):
            apply_pipeline([ParseDate(format="%d/%m/%Y")], ["2024-01-05"])

    def test_split_takes_one_part(self) -> None:
        assert apply_pipeline([Split(separator="|", index=1)], ["Rua A, 10|Recife|PE"]) == "Recife"

    def test_split_strips_whitespace_and_returns_null_when_part_is_missing(self) -> None:
        assert apply_pipeline([Split(separator=",", index=0)], [" a , b"]) == "a"
        assert apply_pipeline([Split(separator=",", index=5)], ["a,b"]) is None

    def test_default_ignores_input(self) -> None:
        assert apply_pipeline([Default(value="BRL")], []) == "BRL"


class TestPipelines:
    def test_concat_then_parse(self) -> None:
        steps: list[Transform] = [
            Concat(separator=" "),
            ParseDate(format="%Y%m%d %H%M", output="timestamp"),
        ]
        assert apply_pipeline(steps, ["20240105", "1430"]) == "2024-01-05T14:30:00"

    def test_concat_skips_null_parts(self) -> None:
        assert apply_pipeline([Concat(separator=" ")], ["Ana", None, "Lima"]) == "Ana Lima"

    def test_concat_of_only_nulls_is_null(self) -> None:
        assert apply_pipeline([Concat()], [None, None]) is None

    def test_null_propagates_through_single_input_steps(self) -> None:
        steps: list[Transform] = [Scale(factor=Decimal("0.01")), Cast(to=ColumnType.DECIMAL)]
        assert apply_pipeline(steps, [None]) is None

    def test_several_inputs_require_concat_first(self) -> None:
        with pytest.raises(TransformError, match="concat"):
            apply_pipeline([Identity()], ["a", "b"])

    def test_single_input_steps_reject_several_inputs_later_in_pipeline(self) -> None:
        with pytest.raises(TransformError, match="one input"):
            apply_pipeline([Identity()], [])


def test_transforms_parse_from_plain_dicts_by_kind() -> None:
    adapter = TypeAdapter(list[Transform])
    steps = adapter.validate_python(
        [{"kind": "scale", "factor": "0.01"}, {"kind": "cast", "to": "decimal"}]
    )

    assert steps == [Scale(factor=Decimal("0.01")), Cast(to=ColumnType.DECIMAL)]


def test_unknown_kind_is_rejected() -> None:
    with pytest.raises(ValueError, match="kind"):
        TypeAdapter(list[Transform]).validate_python([{"kind": "sql", "query": "DROP TABLE x"}])
