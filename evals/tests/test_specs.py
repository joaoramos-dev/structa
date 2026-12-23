from typing import Any

from structa_core.gold import GoldStandard
from structa_core.prediction import PredictionSet
from structa_core.schema import Column, ColumnRef, ColumnType, Schema, Table
from structa_evals.specs import candidate_coverage, spec_metrics

GOLD = GoldStandard.model_validate(
    {
        "pair": "p",
        "split": "dev",
        "source_system": "s",
        "target_system": "t",
        "mappings": [
            {
                "target": "T.name",
                "sources": ["S.first", "S.last"],
                "transforms": [{"kind": "concat", "separator": " "}],
                "difficulty": "medium",
            },
            {
                "target": "T.active",
                "sources": ["S.flag"],
                "transforms": [{"kind": "map_values", "mapping": {"Y": "true", "N": "false"}}],
                "difficulty": "easy",
            },
            {
                "target": "T.price",
                "sources": ["S.cents"],
                "transforms": [{"kind": "scale", "factor": "0.01"}],
                "difficulty": "easy",
            },
        ],
        "no_match": [{"source": "S.audit", "difficulty": "easy"}],
    }
)
TARGET = Schema(
    system="t",
    tables=(
        Table(
            name="T",
            columns=(
                Column(name="name", type=ColumnType.TEXT),
                Column(name="active", type=ColumnType.BOOLEAN),
                Column(name="price", type=ColumnType.DECIMAL),
            ),
        ),
    ),
)
ROWS: dict[str, list[dict[str, str | None]]] = {
    "S": [
        {"first": "Ana", "last": "Lima", "flag": "Y", "cents": "1999", "audit": "x"},
        {"first": "Bia", "last": None, "flag": "N", "cents": "500", "audit": "y"},
    ]
}


def proposal(target: str, sources: list[str], transforms: list[dict[str, Any]]) -> dict[str, Any]:
    return {"target": target, "sources": sources, "transforms": transforms, "confidence": 0.9}


def predictions(mappings: list[dict[str, Any]]) -> PredictionSet:
    chosen: dict[str, list[str]] = {}
    for m in mappings:
        for s in m["sources"]:
            chosen.setdefault(s, []).append(m["target"])
    return PredictionSet.model_validate(
        {
            "pair": "p",
            "split": "dev",
            "system": "llm",
            "version": "1",
            "params": {},
            "predictions": [
                {
                    "source": s,
                    "candidates": [{"target": t, "score": 0.9} for t in targets],
                    "chosen": targets,
                    "confidence": 0.9,
                }
                for s, targets in chosen.items()
            ],
            "mappings": mappings,
        }
    )


def test_equivalent_transforms_count_as_right_even_when_written_differently() -> None:
    result = spec_metrics(
        predictions(
            [
                proposal("T.name", ["S.first", "S.last"], [{"kind": "concat", "separator": " "}]),
                proposal(
                    "T.active",
                    ["S.flag"],
                    [{"kind": "map_values", "mapping": {"Y": "t", "N": "f"}}],
                ),
                proposal("T.price", ["S.cents"], [{"kind": "scale", "factor": "0.010"}]),
            ]
        ),
        GOLD,
        ROWS,
        TARGET,
    )
    # "t"/"f" normalize to the same booleans as "true"/"false"; 0.010 scales like 0.01.
    assert (result.spec_accuracy.hits, result.spec_accuracy.total) == (3, 3)
    assert (result.transform_accuracy.hits, result.transform_accuracy.total) == (3, 3)


def test_a_wrong_or_failing_transform_is_counted_against_the_spec_only() -> None:
    result = spec_metrics(
        predictions(
            [
                proposal("T.name", ["S.last", "S.first"], [{"kind": "concat", "separator": " "}]),
                proposal("T.active", ["S.flag"], [{"kind": "map_values", "mapping": {"Y": "t"}}]),
            ]
        ),
        GOLD,
        ROWS,
        TARGET,
    )
    # name: right link, wrong order. active: unmapped code fails. price: not proposed.
    assert (result.spec_accuracy.hits, result.spec_accuracy.total) == (0, 3)
    assert (result.transform_accuracy.hits, result.transform_accuracy.total) == (0, 2)


def test_link_only_mappers_have_no_spec_metrics() -> None:
    result = spec_metrics(predictions([]).model_copy(update={"mappings": ()}), GOLD, ROWS, TARGET)
    assert result.spec_accuracy.hits == 0
    assert result.transform_accuracy.total == 0


def test_coverage_counts_gold_targets_offered_to_their_source_table() -> None:
    offered = {"S": (ColumnRef.parse("T.name"), ColumnRef.parse("T.active"))}
    coverage = candidate_coverage(offered, GOLD)
    assert (coverage.hits, coverage.total) == (2, 3)
