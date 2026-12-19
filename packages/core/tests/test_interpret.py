from typing import Any

from structa_core.interpret import check_against_samples, interpret, to_predictions
from structa_core.prediction import ProposedMapping
from structa_core.prompt import MappingRequest, TableAnswer
from structa_core.schema import Column, ColumnRef, ColumnType, Schema, Table
from structa_core.transforms import Concat, Identity, MapValues


def ref(text: str) -> ColumnRef:
    return ColumnRef.parse(text)


REQUEST = MappingRequest(
    source_ids={"s1": ref("CUST.FST_NM"), "s2": ref("CUST.LST_NM"), "s3": ref("CUST.ACTV")},
    target_ids={"t1": ref("customers.full_name"), "t2": ref("customers.is_active")},
    payload={},
)


def step(kind: str, **fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "kind": kind,
        "to": "",
        "factor": "",
        "ndigits": 0,
        "mapping": [],
        "format": "",
        "output": "",
        "separator": "",
        "index": 0,
    }
    base.update(fields)
    return base


def mapping(target: str, sources: list[str], steps: list[dict[str, Any]], confidence: float = 0.9):  # type: ignore[no-untyped-def]
    return {
        "target": target,
        "sources": sources,
        "steps": steps,
        "confidence": confidence,
        "evidence": "names match",
    }


def answer(mappings: list[Any], unmatched: list[Any] | None = None) -> TableAnswer:
    return TableAnswer.model_validate({"mappings": mappings, "unmatched": unmatched or []})


FLAG = step(
    "map_values",
    mapping=[
        {"source_code": "Y", "target_value": "true"},
        {"source_code": "N", "target_value": "false"},
    ],
)


def test_maps_ids_back_to_columns_and_transforms() -> None:
    result = interpret(
        answer(
            [
                mapping("t1", ["s1", "s2"], [step("concat", separator=" ")]),
                mapping("t2", ["s3"], [FLAG], 0.8),
            ]
        ),
        REQUEST,
    )
    assert result.issues == ()
    assert result.mappings == (
        ProposedMapping(
            target=ref("customers.full_name"),
            sources=(ref("CUST.FST_NM"), ref("CUST.LST_NM")),
            transforms=(Concat(separator=" "),),
            confidence=0.9,
        ),
        ProposedMapping(
            target=ref("customers.is_active"),
            sources=(ref("CUST.ACTV"),),
            transforms=(MapValues(mapping={"Y": "true", "N": "false"}),),
            confidence=0.8,
        ),
    )


def test_unknown_ids_are_dropped_and_logged() -> None:
    result = interpret(
        answer([mapping("t9", ["s1"], [step("identity")]), mapping("t2", ["s7"], [FLAG])]),
        REQUEST,
    )
    assert result.mappings == ()
    assert any("t9" in issue for issue in result.issues)
    assert any("s7" in issue for issue in result.issues)


def test_an_invalid_transform_turns_the_link_into_no_match() -> None:
    result = interpret(answer([mapping("t2", ["s3"], [step("scale", factor="abc")])]), REQUEST)
    assert result.mappings == ()
    assert ref("CUST.ACTV") in result.unmatched
    assert any("customers.is_active" in issue for issue in result.issues)


def test_several_sources_need_concat_first() -> None:
    result = interpret(answer([mapping("t1", ["s1", "s2"], [step("identity")])]), REQUEST)
    assert result.mappings == ()
    assert any("concat" in issue for issue in result.issues)


def test_a_repeated_target_keeps_the_most_confident_mapping() -> None:
    result = interpret(
        answer(
            [
                mapping("t1", ["s1"], [step("identity")], 0.4),
                mapping("t1", ["s2"], [step("identity")], 0.7),
            ]
        ),
        REQUEST,
    )
    assert [m.sources for m in result.mappings] == [(ref("CUST.LST_NM"),)]
    assert any("more than once" in issue for issue in result.issues)


def test_omitted_sources_become_no_match_with_zero_confidence() -> None:
    result = interpret(
        answer(
            [mapping("t2", ["s3"], [FLAG])],
            [{"source": "s1", "confidence": 0.7, "evidence": "audit"}],
        ),
        REQUEST,
    )
    assert result.unmatched == {ref("CUST.FST_NM"): 0.7, ref("CUST.LST_NM"): 0.0}
    assert any("CUST.LST_NM" in issue and "omitted" in issue for issue in result.issues)


def test_confidence_is_clamped_and_logged() -> None:
    result = interpret(answer([mapping("t2", ["s3"], [FLAG], 1.7)]), REQUEST)
    assert result.mappings[0].confidence == 1.0
    assert result.issues


TARGET = Schema(
    system="modern",
    tables=(
        Table(
            name="customers",
            columns=(
                Column(name="full_name", type=ColumnType.TEXT),
                Column(name="is_active", type=ColumnType.BOOLEAN),
            ),
        ),
    ),
)
ROWS: dict[str, list[dict[str, str | None]]] = {
    "CUST": [
        {"FST_NM": "Ana", "LST_NM": "Lima", "ACTV": "Y"},
        {"FST_NM": "Bia", "LST_NM": None, "ACTV": "X"},
    ]
}


def test_a_mapping_that_fails_on_the_samples_is_never_auto_approved() -> None:
    proposed = (
        ProposedMapping(
            target=ref("customers.is_active"),
            sources=(ref("CUST.ACTV"),),
            transforms=(MapValues(mapping={"Y": "true"}),),
            confidence=0.95,
        ),
        ProposedMapping(
            target=ref("customers.full_name"),
            sources=(ref("CUST.FST_NM"), ref("CUST.LST_NM")),
            transforms=(Concat(separator=" "),),
            confidence=0.9,
        ),
    )
    checked, issues = check_against_samples(proposed, ROWS, TARGET)
    assert checked[0].confidence == 0.0
    assert checked[1] == proposed[1]
    assert len(issues) == 1 and "'X'" in issues[0]


def test_identity_into_a_typed_target_must_fit_the_type() -> None:
    proposed = (
        ProposedMapping(
            target=ref("customers.is_active"),
            sources=(ref("CUST.ACTV"),),
            transforms=(Identity(),),
            confidence=0.9,
        ),
    )
    checked, issues = check_against_samples(proposed, ROWS, TARGET)
    assert checked[0].confidence == 0.0
    assert issues


def test_predictions_rank_chosen_targets_by_confidence() -> None:
    proposed = (
        ProposedMapping(
            target=ref("customers.full_name"),
            sources=(ref("CUST.FST_NM"),),
            transforms=(Identity(),),
            confidence=0.6,
        ),
        ProposedMapping(
            target=ref("customers.is_active"),
            sources=(ref("CUST.FST_NM"),),
            transforms=(Identity(),),
            confidence=0.8,
        ),
    )
    predictions = to_predictions(
        proposed,
        {ref("CUST.ACTV"): 0.7},
        [ref("CUST.FST_NM"), ref("CUST.ACTV"), ref("CUST.LST_NM")],
    )
    first, second, third = predictions
    assert first.chosen == (ref("customers.is_active"), ref("customers.full_name"))
    assert first.confidence == 0.8
    assert second.is_no_match and second.confidence == 0.7
    assert third.is_no_match and third.confidence == 0.0
