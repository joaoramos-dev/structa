"""Relational schema description: the input the mapper works on."""

from __future__ import annotations

from collections.abc import Iterator
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$", max_length=63)]


class ColumnType(StrEnum):
    """Logical column types. Physical types (VARCHAR(30), NUMBER(10,2)) are out of scope."""

    TEXT = "text"
    INTEGER = "integer"
    DECIMAL = "decimal"
    BOOLEAN = "boolean"
    DATE = "date"
    TIMESTAMP = "timestamp"


# Per schema, over all its tables. Both limits keep a prompt within reason (ADR 0009).
MAX_COLUMNS = 2_000
MAX_DESCRIPTION_LENGTH = 500


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ColumnRef(_Frozen):
    table: Identifier
    column: Identifier

    @classmethod
    def parse(cls, text: str) -> ColumnRef:
        table, sep, column = text.partition(".")
        if not sep or not table or not column or "." in column:
            raise ValueError(f"expected 'table.column', got {text!r}")
        return cls(table=table, column=column)

    def __str__(self) -> str:
        return f"{self.table}.{self.column}"


class Column(_Frozen):
    name: Identifier
    type: ColumnType
    nullable: bool = True
    description: str | None = Field(default=None, max_length=MAX_DESCRIPTION_LENGTH)
    # A person says so: no value of this column is shown to a model or remembered.
    sensitive: bool = Field(default=False, exclude_if=lambda value: not value)


class ForeignKey(_Frozen):
    column: Identifier
    ref_table: Identifier
    ref_column: Identifier


class Table(_Frozen):
    name: Identifier
    columns: tuple[Column, ...] = Field(max_length=MAX_COLUMNS)
    primary_key: tuple[Identifier, ...] = Field(default=(), max_length=MAX_COLUMNS)
    foreign_keys: tuple[ForeignKey, ...] = Field(default=(), max_length=MAX_COLUMNS)

    @model_validator(mode="after")
    def _check(self) -> Self:
        names = [c.name for c in self.columns]
        duplicates = sorted({n for n in names if names.count(n) > 1})
        if duplicates:
            raise ValueError(f"duplicate column names in {self.name}: {duplicates}")
        missing_pk = [c for c in self.primary_key if c not in names]
        if missing_pk:
            raise ValueError(f"primary key of {self.name} names unknown columns: {missing_pk}")
        missing_fk = [fk.column for fk in self.foreign_keys if fk.column not in names]
        if missing_fk:
            raise ValueError(f"foreign key of {self.name} names unknown columns: {missing_fk}")
        return self

    def column(self, name: str) -> Column:
        for column in self.columns:
            if column.name == name:
                return column
        raise KeyError(f"{self.name}.{name}")


class Schema(_Frozen):
    system: Identifier
    tables: tuple[Table, ...] = Field(max_length=MAX_COLUMNS)

    @model_validator(mode="after")
    def _check(self) -> Self:
        columns = sum(len(t.columns) for t in self.tables)
        if columns > MAX_COLUMNS:
            raise ValueError(f"{columns} columns, more than the {MAX_COLUMNS} accepted")
        names = [t.name for t in self.tables]
        duplicates = sorted({n for n in names if names.count(n) > 1})
        if duplicates:
            raise ValueError(f"duplicate table names: {duplicates}")
        by_name = {t.name: t for t in self.tables}
        for table in self.tables:
            for fk in table.foreign_keys:
                ref = by_name.get(fk.ref_table)
                if ref is None or fk.ref_column not in {c.name for c in ref.columns}:
                    raise ValueError(
                        f"foreign key {table.name}.{fk.column} references unknown "
                        f"{fk.ref_table}.{fk.ref_column}"
                    )
        return self

    def table(self, name: str) -> Table:
        for table in self.tables:
            if table.name == name:
                return table
        raise KeyError(name)

    def column(self, ref: ColumnRef) -> Column:
        return self.table(ref.table).column(ref.column)

    def column_refs(self) -> Iterator[ColumnRef]:
        for table in self.tables:
            for column in table.columns:
                yield ColumnRef(table=table.name, column=column.name)
