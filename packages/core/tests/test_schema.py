import pytest
from pydantic import ValidationError

from structa_core.schema import Column, ColumnRef, ColumnType, ForeignKey, Schema, Table


def _orders_schema() -> Schema:
    return Schema(
        system="shop",
        tables=(
            Table(
                name="customers",
                columns=(
                    Column(name="id", type=ColumnType.INTEGER, nullable=False),
                    Column(name="email", type=ColumnType.TEXT),
                ),
                primary_key=("id",),
            ),
            Table(
                name="orders",
                columns=(
                    Column(name="id", type=ColumnType.INTEGER, nullable=False),
                    Column(name="customer_id", type=ColumnType.INTEGER, nullable=False),
                ),
                primary_key=("id",),
                foreign_keys=(
                    ForeignKey(column="customer_id", ref_table="customers", ref_column="id"),
                ),
            ),
        ),
    )


def test_column_refs_are_listed_in_declaration_order() -> None:
    refs = [str(ref) for ref in _orders_schema().column_refs()]

    assert refs == ["customers.id", "customers.email", "orders.id", "orders.customer_id"]


def test_lookup_by_ref() -> None:
    column = _orders_schema().column(ColumnRef.parse("customers.email"))

    assert column.type is ColumnType.TEXT


def test_lookup_of_unknown_ref_raises_key_error() -> None:
    with pytest.raises(KeyError):
        _orders_schema().column(ColumnRef.parse("customers.phone"))


def test_column_ref_parse_rejects_malformed_text() -> None:
    with pytest.raises(ValueError, match=r"table\.column"):
        ColumnRef.parse("no_dot_here")


def test_duplicate_column_names_are_rejected() -> None:
    with pytest.raises(ValidationError, match="duplicate column"):
        Table(
            name="t",
            columns=(
                Column(name="a", type=ColumnType.TEXT),
                Column(name="a", type=ColumnType.TEXT),
            ),
        )


def test_primary_key_must_reference_existing_columns() -> None:
    with pytest.raises(ValidationError, match="primary key"):
        Table(name="t", columns=(Column(name="a", type=ColumnType.TEXT),), primary_key=("b",))


def test_foreign_key_must_reference_existing_table_and_column() -> None:
    with pytest.raises(ValidationError, match="foreign key"):
        Schema(
            system="s",
            tables=(
                Table(
                    name="orders",
                    columns=(Column(name="customer_id", type=ColumnType.INTEGER),),
                    foreign_keys=(
                        ForeignKey(column="customer_id", ref_table="customers", ref_column="id"),
                    ),
                ),
            ),
        )


def test_duplicate_table_names_are_rejected() -> None:
    table = Table(name="t", columns=(Column(name="a", type=ColumnType.TEXT),))
    with pytest.raises(ValidationError, match="duplicate table"):
        Schema(system="s", tables=(table, table))


@pytest.mark.parametrize("bad", ["1abc", "a-b", "a b", "", "a;drop"])
def test_identifiers_must_be_plain(bad: str) -> None:
    with pytest.raises(ValidationError):
        Column(name=bad, type=ColumnType.TEXT)


def test_schema_round_trips_through_json() -> None:
    schema = _orders_schema()

    assert Schema.model_validate_json(schema.model_dump_json()) == schema
