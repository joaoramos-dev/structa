"""A real model on a real Ollama server. Run with `uv run pytest -m ollama`.

It proves the integration works, not that the model maps well: small models are not measured.
"""

import os

import pytest

from structa_core.prompt import SYSTEM_PROMPT, TableAnswer, build_request, render_user_message
from structa_core.schema import Column, ColumnRef, ColumnType, Schema, Table
from structa_llm.client import CallSettings
from structa_llm.providers import ollama_sender

pytestmark = pytest.mark.ollama


def test_a_real_model_answers_in_the_expected_format() -> None:
    model = os.environ.get("OLLAMA_MODEL")
    assert model, "OLLAMA_MODEL must name a model the server already has"
    source = Table(name="CUST", columns=(Column(name="CUST_NM", type=ColumnType.TEXT),))
    target = Schema(
        system="new",
        tables=(Table(name="customers", columns=(Column(name="name", type=ColumnType.TEXT),)),),
    )
    request = build_request(
        [(source, [{"CUST_NM": "Ana"}, {"CUST_NM": "Rui Lima"}])],
        [ColumnRef(table="customers", column="name")],
        target,
        {"customers": [{"name": "Eva Reis"}]},
    )

    result = ollama_sender()(
        system=SYSTEM_PROMPT,
        user=render_user_message(request),
        settings=CallSettings(provider="ollama", model=model, thinking="off", max_tokens=2000),
    )

    assert result.stop_reason == "stop"
    assert result.text is not None
    TableAnswer.model_validate_json(result.text)
    assert result.usage.input_tokens > 0
