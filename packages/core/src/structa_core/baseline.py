"""Baseline mapper without AI: link columns by name and type (ADR 0004).

Deterministic and dictionary-free on purpose. It measures how far names and types alone
go, so later phases can show what an LLM adds on top. Standard library only.
"""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher

from structa_core.gold import DatasetSplit
from structa_core.prediction import Candidate, PredictionSet, SourcePrediction
from structa_core.schema import ColumnRef, ColumnType, Schema

BASELINE_VERSION = "1"

# Score of a token that looks like an abbreviation of another (nbr -> number).
ABBREVIATION_SCORE = 0.8
# Column tokens this similar to a table token are a table prefix (CUST_ in CUST_MSTR).
TABLE_PREFIX_SIMILARITY = 0.9

_WORD = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")


def tokenize(name: str) -> tuple[str, ...]:
    """Split an identifier on underscores, camelCase and digits; lowercase every token."""
    tokens: list[str] = []
    for part in re.split(r"[^A-Za-z0-9]+", name):
        tokens.extend(word.lower() for word in _WORD.findall(part))
    return tuple(tokens)


def _is_subsequence(short: str, long: str) -> bool:
    remaining = iter(long)
    return all(char in remaining for char in short)


def token_similarity(a: str, b: str) -> float:
    """1.0 for equal tokens; at least 0.8 for a likely abbreviation; else edit similarity."""
    if a == b:
        return 1.0
    short, long = sorted((a, b), key=lambda t: (len(t), t))
    ratio = SequenceMatcher(None, short, long, autojunk=False).ratio()
    abbreviation = (
        2 <= len(short) < len(long) and short[0] == long[0] and _is_subsequence(short, long)
    )
    return max(ratio, ABBREVIATION_SCORE) if abbreviation else ratio


def name_similarity(a: tuple[str, ...], b: tuple[str, ...]) -> float:
    """Soft Dice coefficient: each token counts by its best match on the other side."""
    if not a or not b:
        return 0.0
    forward = sum(max(token_similarity(x, y) for y in b) for x in a)
    backward = sum(max(token_similarity(y, x) for x in a) for y in b)
    return (forward + backward) / (len(a) + len(b))


def column_tokens(column: str, table: str) -> tuple[str, ...]:
    """Column tokens without the ones that repeat the table name, unless nothing is left."""
    tokens = tokenize(column)
    table_tokens = tokenize(table)
    kept = tuple(
        t
        for t in tokens
        if all(token_similarity(t, u) < TABLE_PREFIX_SIMILARITY for u in table_tokens)
    )
    return kept or tokens


_NUMERIC = frozenset({ColumnType.INTEGER, ColumnType.DECIMAL})
_TEMPORAL = frozenset({ColumnType.DATE, ColumnType.TIMESTAMP})


def type_compatibility(source: ColumnType, target: ColumnType) -> float:
    """1.0 same type; 0.7 same family (numbers, dates); 0.4 text parsed or printed; else 0."""
    if source == target:
        return 1.0
    pair = {source, target}
    if pair <= _NUMERIC or pair <= _TEMPORAL:
        return 0.7
    if ColumnType.TEXT in pair:
        return 0.4
    return 0.0


@dataclass(frozen=True)
class Features:
    column: float
    table: float
    type: float


@dataclass(frozen=True)
class BaselineParams:
    column_weight: float
    table_weight: float
    type_weight: float
    threshold: float
    top_k: int = 5

    def __post_init__(self) -> None:
        values = (self.column_weight, self.table_weight, self.type_weight, self.threshold)
        if any(not 0.0 <= v <= 1.0 for v in values):
            raise ValueError("weights and threshold must be between 0 and 1")
        total = self.column_weight + self.table_weight + self.type_weight
        if not math.isclose(total, 1.0, abs_tol=1e-9):
            raise ValueError(f"weights must sum to 1, got {total}")
        if self.top_k < 1:
            raise ValueError("top_k must be at least 1")

    def score(self, features: Features) -> float:
        value = (
            self.column_weight * features.column
            + self.table_weight * features.table
            + self.type_weight * features.type
        )
        # Rounded so reports are byte-identical across platforms.
        return round(min(max(value, 0.0), 1.0), 6)


ScoredPairs = dict[ColumnRef, list[tuple[ColumnRef, Features]]]


def score_pairs(source: Schema, target: Schema) -> ScoredPairs:
    """Features of every (source column, target column) pair, in schema order."""
    targets = [
        (
            ColumnRef(table=table.name, column=column.name),
            column.type,
            column_tokens(column.name, table.name),
        )
        for table in target.tables
        for column in table.columns
    ]
    target_tables = {t.name: tokenize(t.name) for t in target.tables}
    result: ScoredPairs = {}
    for table in source.tables:
        source_table = tokenize(table.name)
        table_scores = {
            name: name_similarity(source_table, tokens) for name, tokens in target_tables.items()
        }
        for column in table.columns:
            tokens = column_tokens(column.name, table.name)
            result[ColumnRef(table=table.name, column=column.name)] = [
                (
                    ref,
                    Features(
                        column=name_similarity(tokens, target_tokens),
                        table=table_scores[ref.table],
                        type=type_compatibility(column.type, target_type),
                    ),
                )
                for ref, target_type, target_tokens in targets
            ]
    return result


def rank(
    source: ColumnRef, pairs: list[tuple[ColumnRef, Features]], params: BaselineParams
) -> SourcePrediction:
    scored = sorted(((params.score(f), ref) for ref, f in pairs), key=lambda s: (-s[0], str(s[1])))
    candidates = tuple(Candidate(target=ref, score=score) for score, ref in scored[: params.top_k])
    best = candidates[0].score if candidates else 0.0
    chosen = (candidates[0].target,) if candidates and best >= params.threshold else ()
    return SourcePrediction(source=source, candidates=candidates, chosen=chosen, confidence=best)


def predict_from_pairs(
    pairs: ScoredPairs, params: BaselineParams, *, pair: str, split: DatasetSplit
) -> PredictionSet:
    return PredictionSet(
        pair=pair,
        split=split,
        system="baseline",
        version=BASELINE_VERSION,
        params=asdict(params),
        predictions=tuple(rank(source, row, params) for source, row in pairs.items()),
    )


def predict(
    source: Schema, target: Schema, params: BaselineParams, *, pair: str, split: DatasetSplit
) -> PredictionSet:
    return predict_from_pairs(score_pairs(source, target), params, pair=pair, split=split)
