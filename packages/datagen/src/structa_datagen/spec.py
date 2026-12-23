"""Declarative system specs: one list of columns gives both the schema and the rows."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from structa_core.schema import Column, ColumnType, ForeignKey, Schema, Table
from structa_core.transforms import Value
from structa_datagen.world import World

Getter = Callable[[Any], Value]


@dataclass(frozen=True)
class Col:
    name: str
    type: ColumnType
    get: Getter
    nullable: bool = True
    description: str | None = None


def col(
    name: str,
    type_: ColumnType,
    get: Getter,
    *,
    nullable: bool = True,
    description: str | None = None,
) -> Col:
    return Col(name, type_, get, nullable, description)


@dataclass(frozen=True)
class TableSpec:
    name: str
    entities: Callable[[World], Sequence[Any]]
    columns: tuple[Col, ...]
    primary_key: tuple[str, ...] = ()
    foreign_keys: tuple[ForeignKey, ...] = ()

    def table(self) -> Table:
        return Table(
            name=self.name,
            columns=tuple(
                Column(name=c.name, type=c.type, nullable=c.nullable, description=c.description)
                for c in self.columns
            ),
            primary_key=self.primary_key,
            foreign_keys=self.foreign_keys,
        )

    def rows(self, world: World) -> list[dict[str, Value]]:
        return [{c.name: c.get(e) for c in self.columns} for e in self.entities(world)]


@dataclass(frozen=True)
class SystemSpec:
    system: str
    tables: tuple[TableSpec, ...]

    def schema(self) -> Schema:
        return Schema(system=self.system, tables=tuple(t.table() for t in self.tables))

    def render(self, world: World) -> dict[str, list[dict[str, Value]]]:
        return {t.name: t.rows(world) for t in self.tables}


@dataclass(frozen=True)
class PairSpec:
    name: str
    split: str
    seed: int
    source: SystemSpec
    target: SystemSpec
    sizes: dict[str, int] = field(default_factory=dict)


def fk(column: str, ref_table: str, ref_column: str) -> ForeignKey:
    return ForeignKey(column=column, ref_table=ref_table, ref_column=ref_column)
