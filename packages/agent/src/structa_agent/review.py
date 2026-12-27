"""The review file: what a person sees, edits and approves (ADR 0007).

The file carries the digest of the proposal it was made from. An approval is only valid
for that exact proposal, so an old file can never approve something the person did not see.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from structa_core.assemble import Assembly, assemble
from structa_core.gold import Ref
from structa_core.prediction import ProposedMapping
from structa_core.schema import ColumnRef, Schema
from structa_core.text import load_yaml
from structa_core.transforms import Default, Transform

HELP = """\
# Revisão da migração. Edite este arquivo e devolva com:
#   structa-agent resume {thread} --review ARQUIVO
#
# decision: approve, reject ou pending. Aprovar exige reviewer preenchido.
# mappings: corrija sources e transforms, apague ou acrescente itens. Vale o que ficar aqui.
# constants: valor fixo para uma coluna sem origem, como sales.currency: BRL.
# accept_alerts: colunas cujo alerta você viu e aceita; o agente não tenta corrigi-las.
# accept_left_out: true aceita migrar sem o que aparece em left_out.
# remember: true guarda os vínculos aprovados na memória, para as próximas migrações.
# alerts, left_out, issues e changed são só informação; editá-los não muda nada.
"""


class ReviewError(ValueError):
    """The review cannot be used. The message says what to fix."""


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ReviewedMapping(_Strict):
    target: Ref
    sources: tuple[Ref, ...] = Field(min_length=1)
    transforms: tuple[Transform, ...] = ()
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class Review(_Strict):
    proposal: str
    decision: Literal["pending", "approve", "reject"]
    reviewer: str = ""
    remember: bool = False
    accept_left_out: bool = False
    accept_alerts: tuple[Ref, ...] = ()
    constants: dict[str, str] = Field(default_factory=dict)
    mappings: tuple[ReviewedMapping, ...] = ()
    # Shown to the person; ignored when the file comes back.
    alerts: Any = None
    left_out: Any = None
    issues: Any = None
    changed: Any = None
    error: Any = None


@dataclass(frozen=True)
class Approved:
    mappings: tuple[ProposedMapping, ...]
    constants: dict[str, str]
    accepted: tuple[str, ...]
    corrected: tuple[str, ...]
    assembly: Assembly


def dump_mapping(mapping: ProposedMapping) -> dict[str, Any]:
    data = mapping.model_dump(mode="json")
    # Refs become "table.column", as a person writes them.
    data["target"] = str(mapping.target)
    data["sources"] = [str(s) for s in mapping.sources]
    return data


class _NoAliasDumper(yaml.SafeDumper):
    """Write repeated values in full: a file with aliases is refused when it comes back."""

    def ignore_aliases(self, data: Any) -> bool:
        return True


def render_review(thread: str, state: Mapping[str, Any]) -> str:
    data: dict[str, Any] = {
        "proposal": state["digest"],
        "decision": "pending",
        "reviewer": "",
        "remember": state["remember"],
        "accept_left_out": False,
        "accept_alerts": list(state["accepted"]),
        "error": state.get("error"),
        "left_out": state["left_out"],
        "alerts": state["alerts"],
        "changed": state["changed"],
        "issues": state["issues"],
        "constants": state["constants"],
        "mappings": state["mappings"],
    }
    body = yaml.dump(data, Dumper=_NoAliasDumper, sort_keys=False, allow_unicode=True, width=100)
    return HELP.format(thread=thread) + "\n" + body


def parse_review(text: str) -> Review:
    try:
        return Review.model_validate(load_yaml(text))
    except yaml.YAMLError as exc:
        raise ReviewError(f"not valid YAML: {exc}") from exc
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise ReviewError(f"{where or 'review'}: {first['msg']}") from exc


def constants_of(values: Mapping[str, str], target: Schema) -> dict[ColumnRef, Default]:
    found = {}
    known = set(target.column_refs())
    for name, value in values.items():
        try:
            ref = ColumnRef.parse(name)
        except ValueError as exc:
            raise ReviewError(f"constants: {exc}") from exc
        if ref not in known:
            raise ReviewError(f"constants: unknown target column {ref}")
        found[ref] = Default(value=value)
    return found


def _same(a: ProposedMapping | None, b: ProposedMapping) -> bool:
    return a is not None and (a.sources, a.transforms) == (b.sources, b.transforms)


def apply_review(
    review: Review,
    digest: str,
    proposed: Sequence[ProposedMapping],
    source: Schema,
    target: Schema,
) -> Approved:
    """What the person approved, checked against the schemas. Raises ``ReviewError``."""
    if review.proposal != digest:
        raise ReviewError("this review was made for another proposal; run show again")
    if not review.reviewer.strip():
        raise ReviewError("reviewer is empty; an approval needs a name")
    sources, targets = set(source.column_refs()), set(target.column_refs())
    seen: set[ColumnRef] = set()
    for item in review.mappings:
        if item.target not in targets:
            raise ReviewError(f"unknown target column {item.target}")
        if item.target in seen:
            raise ReviewError(f"{item.target} is mapped twice")
        seen.add(item.target)
        for ref in item.sources:
            if ref not in sources:
                raise ReviewError(f"{item.target}: unknown source column {ref}")
    for ref in review.accept_alerts:
        if ref not in targets:
            raise ReviewError(f"accept_alerts: unknown target column {ref}")
    mappings = tuple(ProposedMapping(**dict(item)) for item in review.mappings)
    try:
        assembly = assemble(mappings, constants_of(review.constants, target), source, target)
    except ValidationError as exc:
        raise ReviewError(str(exc.errors()[0]["msg"])) from exc
    if assembly.spec is None:
        raise ReviewError("nothing can be migrated: " + "; ".join(assembly.left_out))
    if assembly.left_out and not review.accept_left_out:
        raise ReviewError(
            "left out of the migration: "
            + "; ".join(assembly.left_out)
            + ". Fix it or set accept_left_out: true"
        )
    before = {m.target: m for m in proposed}
    return Approved(
        mappings=mappings,
        constants=dict(review.constants),
        accepted=tuple(str(r) for r in review.accept_alerts),
        corrected=tuple(str(m.target) for m in mappings if not _same(before.get(m.target), m)),
        assembly=assembly,
    )
