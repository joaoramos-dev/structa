"""What a proposal would send to the model, for a person to read before sending anything."""

from __future__ import annotations

from collections.abc import Sequence

from structa_agent.graph import proposal_request
from structa_agent.inputs import Inputs
from structa_core.agent_prompt import render_agent_message, system_prompt
from structa_core.memory import Recalled


def render_preview(inputs: Inputs, recalled: Sequence[Recalled] = ()) -> str:
    """The columns whose real values are shown, then the exact text of the call."""
    request = proposal_request(inputs)
    shown = [
        f"  {c['table']}.{c['name']}: {', '.join(c['samples'])}"
        for side in ("source_columns", "target_columns")
        for c in request.payload[side]
        if c["categorical"]
    ]
    return "\n".join(
        [
            "Real values that would be sent, taken for codes:",
            *(shown or ["  none"]),
            "",
            "Every other sample goes masked. Names and descriptions of tables and columns go as",
            'they are. To hide the values of a column, give it "sensitive": true in the schema.',
            "",
            "===== system =====",
            system_prompt(memory=bool(recalled), problems=False),
            "",
            "===== user =====",
            render_agent_message(request, recalled),
            "",
        ]
    )
