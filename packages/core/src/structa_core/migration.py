"""Migration specification: what to load into each target table, and how.

It is the contract between whoever decides the mapping (a person, the gold
standard or a model, through ``assemble``) and the deterministic code that generates the SQL.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from structa_core.gold import GoldStandard
from structa_core.schema import Identifier, Schema, Table
from structa_core.text import load_yaml
from structa_core.transforms import Concat, Default, Transform

# Column that numbers the rows of each staged source table.
ROW_COLUMN = "structa_row"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ColumnRule(_Frozen):
    """How to fill one target column from columns of the rule's source table."""

    target: Identifier
    sources: tuple[Identifier, ...] = ()
    transforms: tuple[Transform, ...] = ()

    @model_validator(mode="after")
    def _check(self) -> Self:
        first = self.transforms[0] if self.transforms else None
        if any(isinstance(t, Concat | Default) for t in self.transforms[1:]):
            raise ValueError(f"{self.target}: concat and default must be the first step")
        if isinstance(first, Default):
            if self.sources:
                raise ValueError(f"{self.target}: default takes no source")
        elif not self.sources:
            raise ValueError(f"{self.target}: needs a source or a default")
        elif len(self.sources) > 1 and not isinstance(first, Concat):
            raise ValueError(f"{self.target}: several sources need concat as the first step")
        return self


class TableRule(_Frozen):
    """One target table, filled from one source table, row by row."""

    target: Identifier
    source: Identifier
    columns: tuple[ColumnRule, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check(self) -> Self:
        names = [c.target for c in self.columns]
        repeated = sorted({n for n in names if names.count(n) > 1})
        if repeated:
            raise ValueError(f"{self.target}: columns filled more than once: {repeated}")
        return self


class MigrationSpec(_Frozen):
    source_system: Identifier
    target_system: Identifier
    tables: tuple[TableRule, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check(self) -> Self:
        names = [t.target for t in self.tables]
        repeated = sorted({n for n in names if names.count(n) > 1})
        if repeated:
            raise ValueError(f"target tables filled more than once: {repeated}")
        return self

    def to_yaml(self) -> str:
        data = self.model_dump(mode="json")
        for table in data["tables"]:
            for column in table["columns"]:
                for optional in ("sources", "transforms"):
                    if not column[optional]:
                        del column[optional]
        return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)


def load_spec(text: str) -> MigrationSpec:
    data: Any = load_yaml(text)
    return MigrationSpec.model_validate(data)


def spec_from_gold(gold: GoldStandard) -> MigrationSpec:
    """The specification that a gold standard describes."""
    columns: dict[str, list[ColumnRule]] = defaultdict(list)
    sources: dict[str, set[str]] = defaultdict(set)
    for mapping in gold.mappings:
        table = mapping.target.table
        sources[table].add(mapping.sources[0].table)
        columns[table].append(
            ColumnRule(
                target=mapping.target.column,
                sources=tuple(s.column for s in mapping.sources),
                transforms=mapping.transforms,
            )
        )
    for default in gold.target_defaults:
        columns[default.target.table].append(
            ColumnRule(target=default.target.column, transforms=default.transforms)
        )

    rules = []
    for table, rule_columns in columns.items():
        found = sorted(sources[table])
        if len(found) != 1:
            raise ValueError(f"{table}: needs exactly one source table, found {found}")
        rules.append(TableRule(target=table, source=found[0], columns=tuple(rule_columns)))
    return MigrationSpec(
        source_system=gold.source_system, target_system=gold.target_system, tables=tuple(rules)
    )


def load_order(spec: MigrationSpec, target: Schema) -> list[TableRule]:
    """Rules with every table after the tables its foreign keys point to."""
    pending = {rule.target: rule for rule in spec.tables}
    ordered: list[TableRule] = []
    while pending:
        ready = [
            rule
            for name, rule in pending.items()
            if not any(fk.ref_table in pending for fk in target.table(name).foreign_keys)
        ]
        if not ready:
            raise ValueError(f"foreign keys form a cycle: {sorted(pending)}")
        for rule in ready:
            ordered.append(rule)
            del pending[rule.target]
    return ordered


def _table(schema: Schema, name: str) -> Table | None:
    return next((t for t in schema.tables if t.name == name), None)


def validate_spec(spec: MigrationSpec, source: Schema, target: Schema) -> list[str]:
    """Problems that need both schemas to detect. Empty list means it can be generated."""
    errors: list[str] = []
    if spec.source_system != source.system:
        errors.append(f"source system is {source.system}, spec says {spec.source_system}")
    if spec.target_system != target.system:
        errors.append(f"target system is {target.system}, spec says {spec.target_system}")

    migrated = {rule.target for rule in spec.tables}
    for rule in spec.tables:
        source_table, target_table = _table(source, rule.source), _table(target, rule.target)
        if source_table is None:
            errors.append(f"unknown source table: {rule.source}")
        if target_table is None:
            errors.append(f"unknown target table: {rule.target}")
        if source_table is None or target_table is None:
            continue

        source_names = {c.name for c in source_table.columns}
        if ROW_COLUMN in source_names:
            errors.append(f"{rule.source}.{ROW_COLUMN}: column name reserved by Structa")
        for name in sorted({s for c in rule.columns for s in c.sources} - source_names):
            errors.append(f"unknown source column: {rule.source}.{name}")

        filled = {c.target for c in rule.columns}
        for name in sorted(filled - {c.name for c in target_table.columns}):
            errors.append(f"unknown target column: {rule.target}.{name}")
        for column in target_table.columns:
            required = not column.nullable or column.name in target_table.primary_key
            if required and column.name not in filled:
                errors.append(f"required target column not filled: {rule.target}.{column.name}")

        for fk in target_table.foreign_keys:
            name = f"{rule.target}.{fk.column}"
            if fk.ref_table == rule.target:
                errors.append(f"{name}: references to the same table are not supported")
            elif target.table(fk.ref_table).primary_key != (fk.ref_column,):
                errors.append(f"{name}: must reference the primary key of {fk.ref_table}")
            elif fk.column in filled and fk.ref_table not in migrated:
                errors.append(f"{name}: references {fk.ref_table}, which is not migrated")
            elif (
                target_table.column(fk.column).type
                is not target.table(fk.ref_table).column(fk.ref_column).type
            ):
                errors.append(f"{name}: type differs from {fk.ref_table}.{fk.ref_column}")
    if not errors:
        try:
            load_order(spec, target)
        except ValueError as exc:
            errors.append(str(exc))
    return errors
