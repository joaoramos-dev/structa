import pytest
from pydantic import ValidationError

from structa_core.prediction import Candidate, PredictionSet, ProposedMapping, SourcePrediction
from structa_core.schema import ColumnRef


def ref(text: str) -> ColumnRef:
    return ColumnRef.parse(text)


def prediction(**overrides: object) -> SourcePrediction:
    data: dict[str, object] = {
        "source": "CUST.FST_NM",
        "candidates": [
            {"target": "customers.first_name", "score": 0.9},
            {"target": "customers.last_name", "score": 0.4},
        ],
        "chosen": ["customers.first_name"],
        "confidence": 0.9,
    }
    data.update(overrides)
    return SourcePrediction.model_validate(data)


def test_parses_refs_from_text() -> None:
    p = prediction()
    assert p.source == ref("CUST.FST_NM")
    assert p.candidates[0] == Candidate(target=ref("customers.first_name"), score=0.9)
    assert p.chosen == (ref("customers.first_name"),)
    assert not p.is_no_match


def test_empty_choice_means_no_match() -> None:
    assert prediction(chosen=[], confidence=0.6).is_no_match


def test_candidates_must_be_ranked_best_first() -> None:
    with pytest.raises(ValidationError, match="best first"):
        prediction(
            candidates=[
                {"target": "customers.last_name", "score": 0.4},
                {"target": "customers.first_name", "score": 0.9},
            ]
        )


def test_candidates_must_not_repeat_targets() -> None:
    with pytest.raises(ValidationError, match="repeat"):
        prediction(
            candidates=[
                {"target": "customers.first_name", "score": 0.9},
                {"target": "customers.first_name", "score": 0.8},
            ]
        )


def test_chosen_targets_come_from_candidates() -> None:
    with pytest.raises(ValidationError, match="not among the candidates"):
        prediction(chosen=["customers.email"])


def test_scores_are_between_zero_and_one() -> None:
    with pytest.raises(ValidationError):
        prediction(candidates=[{"target": "customers.first_name", "score": 1.5}])


def test_set_rejects_two_predictions_for_one_source() -> None:
    with pytest.raises(ValidationError, match="more than once"):
        PredictionSet(
            pair="p",
            split="dev",
            system="baseline",
            version="1",
            params={},
            predictions=(prediction(), prediction()),
        )


def test_set_round_trips_through_json() -> None:
    original = PredictionSet(
        pair="p",
        split="dev",
        system="baseline",
        version="1",
        params={"threshold": 0.5},
        predictions=(prediction(),),
    )
    again = PredictionSet.model_validate_json(original.model_dump_json())
    assert again == original
    assert again.by_source()[ref("CUST.FST_NM")] == original.predictions[0]


def proposed(**overrides: object) -> ProposedMapping:
    data: dict[str, object] = {
        "target": "customers.first_name",
        "sources": ["CUST.FST_NM"],
        "transforms": [{"kind": "identity"}],
        "confidence": 0.9,
    }
    data.update(overrides)
    return ProposedMapping.model_validate(data)


def test_set_carries_proposed_mappings_with_transforms() -> None:
    original = PredictionSet(
        pair="p",
        split="dev",
        system="llm",
        version="1",
        params={},
        predictions=(prediction(),),
        mappings=(proposed(),),
    )
    again = PredictionSet.model_validate_json(original.model_dump_json())
    assert again.mappings == (proposed(),)


def test_mappings_default_to_empty_for_link_only_mappers() -> None:
    p = PredictionSet(
        pair="p", split="dev", system="baseline", version="1", params={}, predictions=()
    )
    assert p.mappings == ()


def test_a_proposed_mapping_must_agree_with_the_chosen_links() -> None:
    with pytest.raises(ValidationError, match="not chosen"):
        PredictionSet(
            pair="p",
            split="dev",
            system="llm",
            version="1",
            params={},
            predictions=(prediction(chosen=[], confidence=0.5),),
            mappings=(proposed(),),
        )


def test_a_target_is_proposed_once() -> None:
    with pytest.raises(ValidationError, match="proposed more than once"):
        PredictionSet(
            pair="p",
            split="dev",
            system="llm",
            version="1",
            params={},
            predictions=(prediction(),),
            mappings=(proposed(), proposed()),
        )
