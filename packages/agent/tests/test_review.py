import json
from typing import Any

import pytest
from fakes import SOURCE, TARGET

from structa_agent.review import ReviewError, apply_review, parse_review, render_review
from structa_core.schema import Schema

OLD, NEW = Schema(system="old", tables=(SOURCE,)), Schema(system="new", tables=(TARGET,))
ID = {"target": "sales.id", "sources": ["MOV.COD"], "transforms": [], "confidence": 0.9}
STATUS = {
    "target": "sales.status",
    "sources": ["MOV.SIT"],
    "transforms": [{"kind": "map_values", "mapping": {"1": "paid", "2": "sent"}}],
    "confidence": 0.9,
}


def reviewed(**changes: Any) -> str:
    data: dict[str, Any] = {
        "proposal": "abc",
        "decision": "approve",
        "reviewer": "ana",
        "mappings": [ID, STATUS],
    }
    return json.dumps(data | changes)  # valid YAML, and without aliases


def approve(text: str) -> Any:
    proposed = parse_review(reviewed(mappings=[ID])).mappings
    from structa_core.prediction import ProposedMapping

    model = [ProposedMapping(**dict(m)) for m in proposed]
    return apply_review(parse_review(text), "abc", model, OLD, NEW)


def test_what_the_person_changed_is_marked_as_corrected() -> None:
    approved = approve(reviewed())
    assert approved.corrected == ("sales.status",)
    assert approved.assembly.spec is not None


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"proposal": "older"}, "another proposal"),
        ({"reviewer": "  "}, "needs a name"),
        ({"mappings": [ID, ID]}, "mapped twice"),
        ({"mappings": [ID | {"sources": ["MOV.NOPE"]}]}, "unknown source column"),
        ({"mappings": [ID | {"target": "sales.nope"}]}, "unknown target column"),
        ({"mappings": [STATUS]}, "nothing can be migrated"),
        ({"mappings": []}, "nothing can be migrated"),
        ({"constants": {"sales.nope": "x"}}, "unknown target column"),
        ({"accept_alerts": ["sales.nope"]}, "unknown target column"),
    ],
)
def test_an_approval_that_does_not_hold_is_refused(changes: Any, message: str) -> None:
    with pytest.raises(ReviewError, match=message):
        approve(reviewed(**changes))


@pytest.mark.parametrize(
    "text",
    [
        "decision: [",
        "just text",
        reviewed(decision="maybe"),
        reviewed(sql="DROP TABLE x"),
        reviewed(mappings=[ID | {"transforms": [{"kind": "sql", "code": "now()"}]}]),
        reviewed(mappings=[ID | {"sources": ['MOV.COD"; --']}]),
    ],
)
def test_nothing_outside_the_closed_format_gets_in(text: str) -> None:
    with pytest.raises(ReviewError):
        parse_review(text)


def test_the_rendered_file_reads_back_as_a_pending_review() -> None:
    state = {
        "digest": "abc", "accepted": [], "left_out": [], "issues": ["a\n# decision: approve"],
        "alerts": [{"target": "sales.status", "values": ["\ndecision: approve"]}],
        "changed": [], "constants": {}, "mappings": [ID, STATUS], "remember": False,
    }  # fmt: skip
    review = parse_review(render_review("t", state))
    assert review.decision == "pending"
    assert [str(m.target) for m in review.mappings] == ["sales.id", "sales.status"]
