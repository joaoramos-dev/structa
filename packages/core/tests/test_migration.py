from pathlib import Path

import pytest

from structa_core.gold import load_gold
from structa_core.migration import (
    ColumnRule,
    MigrationSpec,
    TableRule,
    load_order,
    load_spec,
    spec_from_gold,
    validate_spec,
)
from structa_core.schema import Column, ColumnType, ForeignKey, Schema, Table
from structa_core.transforms import Concat, Default, Identity

DATASETS = Path(__file__).parents[3] / "datasets"
INTEGER = ColumnType.INTEGER


def _source() -> Schema:
    return Schema(
        system="old",
        tables=(
            Table(name="CLI", columns=(Column(name="ID", type=INTEGER),)),
            Table(name="PED", columns=(Column(name="ID", type=INTEGER),)),
        ),
    )


def _target(*, parent_nullable: bool = True) -> Schema:
    orders = Table(
        name="orders",
        columns=(
            Column(name="id", type=INTEGER, nullable=False),
            Column(name="customer_id", type=INTEGER, nullable=parent_nullable),
        ),
        primary_key=("id",),
        foreign_keys=(ForeignKey(column="customer_id", ref_table="customers", ref_column="id"),),
    )
    customers = Table(
        name="customers",
        columns=(Column(name="id", type=INTEGER, nullable=False),),
        primary_key=("id",),
    )
    return Schema(system="new", tables=(orders, customers))


def _rule(target: str, source: str, *columns: str) -> TableRule:
    return TableRule(
        target=target,
        source=source,
        columns=tuple(ColumnRule(target=c, sources=("ID",)) for c in columns),
    )


def _spec(*rules: TableRule) -> MigrationSpec:
    return MigrationSpec(source_system="old", target_system="new", tables=rules)


@pytest.mark.parametrize(
    "gold_path", sorted(DATASETS.glob("*/*/gold.yaml")), ids=lambda p: p.parent.name
)
def test_every_gold_standard_becomes_a_valid_specification(gold_path: Path) -> None:
    folder = gold_path.parent
    source, target = (
        Schema.model_validate_json((folder / f"{side}.schema.json").read_text(encoding="utf-8"))
        for side in ("source", "target")
    )

    spec = spec_from_gold(load_gold(gold_path.read_text(encoding="utf-8")))

    assert validate_spec(spec, source, target) == []
    assert load_spec(spec.to_yaml()) == spec


def test_parents_load_before_children() -> None:
    spec = _spec(_rule("orders", "PED", "id", "customer_id"), _rule("customers", "CLI", "id"))

    assert [r.target for r in load_order(spec, _target())] == ["customers", "orders"]


def test_validation_reports_every_problem() -> None:
    spec = _spec(
        TableRule(
            target="orders",
            source="PED",
            columns=(
                ColumnRule(target="customer_id", sources=("NOPE",)),
                ColumnRule(target="ghost", sources=("ID",)),
            ),
        ),
        _rule("ghosts", "PED", "id"),
    )

    assert validate_spec(spec, _source(), _target()) == [
        "unknown source column: PED.NOPE",
        "unknown target column: orders.ghost",
        "required target column not filled: orders.id",
        "orders.customer_id: references customers, which is not migrated",
        "unknown target table: ghosts",
    ]


def test_a_required_column_must_be_filled() -> None:
    spec = _spec(_rule("orders", "PED", "id"))

    assert validate_spec(spec, _source(), _target()) == []
    assert validate_spec(spec, _source(), _target(parent_nullable=False)) == [
        "required target column not filled: orders.customer_id"
    ]


@pytest.mark.parametrize(
    ("sources", "transforms", "message"),
    [
        ((), (), "needs a source"),
        (("A",), (Default(value="x"),), "takes no source"),
        (("A", "B"), (), "concat"),
        (("A",), (Identity(), Concat()), "first step"),
    ],
)
def test_impossible_column_rules_are_rejected(
    sources: tuple[str, ...], transforms: tuple[Identity | Concat | Default, ...], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        ColumnRule(target="t", sources=sources, transforms=transforms)


def test_names_that_are_not_identifiers_are_rejected() -> None:
    with pytest.raises(ValueError, match="pattern"):
        _rule('orders"; DROP TABLE x; --', "PED", "id")
