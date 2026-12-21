"""Unit tests of the generated text. Its behaviour is tested on PostgreSQL in packages/migrate."""

from pathlib import Path

import pytest

from structa_core.etl_sql import generate, render_script
from structa_core.gold import load_gold
from structa_core.migration import ColumnRule, MigrationSpec, TableRule, spec_from_gold
from structa_core.schema import Column, ColumnType, Schema, Table
from structa_core.transforms import Default, MapValues, Transform

PAIR = Path(__file__).parents[3] / "datasets" / "dev" / "loja_a__plataforma_x"


def _pair() -> tuple[MigrationSpec, Schema, Schema]:
    source, target = (
        Schema.model_validate_json((PAIR / f"{side}.schema.json").read_text(encoding="utf-8"))
        for side in ("source", "target")
    )
    gold = load_gold((PAIR / "gold.yaml").read_text(encoding="utf-8"))
    return spec_from_gold(gold), source, target


def _tiny(*transforms: Transform, sources: tuple[str, ...] = ("A",)) -> str:
    source = Schema(
        system="old", tables=(Table(name="T", columns=(Column(name="A", type=ColumnType.TEXT),)),)
    )
    target = Schema(
        system="new", tables=(Table(name="t", columns=(Column(name="a", type=ColumnType.TEXT),)),)
    )
    rule = ColumnRule(target="a", sources=sources, transforms=transforms)
    spec = MigrationSpec(
        source_system="old",
        target_system="new",
        tables=(TableRule(target="t", source="T", columns=(rule,)),),
    )
    return generate(spec, source, target).load


def test_the_same_specification_always_gives_the_same_script() -> None:
    spec, source, target = _pair()

    first = render_script(generate(spec, source, target), spec)

    assert first == render_script(generate(spec, source, target), spec)
    assert first.count("\\copy ") == 6


def test_an_invalid_specification_generates_nothing() -> None:
    spec, _, target = _pair()

    with pytest.raises(ValueError, match="source system"):
        generate(spec, target, target)


def test_texts_from_the_specification_are_quoted() -> None:
    attack = "x'; DROP SCHEMA new CASCADE; --"

    load = _tiny(MapValues(mapping={attack: attack}))

    assert "'x''; DROP SCHEMA new CASCADE; --'" in load
    assert "'x'; DROP" not in load


def test_nul_characters_are_refused() -> None:
    with pytest.raises(ValueError, match="NUL"):
        _tiny(Default(value="a\x00b"), sources=())


def test_foreign_keys_must_have_the_type_of_the_key_they_point_to() -> None:
    spec, source, target = _pair()
    data = target.model_dump(mode="json")
    orders = next(t for t in data["tables"] if t["name"] == "orders")
    next(c for c in orders["columns"] if c["name"] == "customer_id")["type"] = "text"

    with pytest.raises(ValueError, match=r"type differs from customers\.id"):
        generate(spec, source, Schema.model_validate(data))
