from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from rebuttalflow.adapters import claude_json, codex_json
from rebuttalflow.controller.feedback import manage
from rebuttalflow.controller.project import Project
from rebuttalflow.controller.redteam import packet

Agent = Literal["claude", "codex"]


class Suggestion(BaseModel, extra="forbid"):
    replacement: str = Field(min_length=1, max_length=32000)


class Critique(BaseModel, extra="forbid"):
    severity: Literal["dealbreaker", "major", "minor"]
    target: str
    critique: str
    predicted_score_shift: str | None = None


class Assessment(BaseModel, extra="forbid"):
    findings: list[Critique]


def ask(
    agent: Agent, role: str, instruction: str, context: object, schema: dict[str, Any]
) -> str:
    request = claude_json.request if agent == "claude" else codex_json.request
    with TemporaryDirectory(prefix="rf-packet-") as tmp:
        return request(
            role, instruction, context, schema, Path(tmp), 120, fictional=False
        )


def run_blind(p: Project, persona: str, agent: Agent) -> dict[str, Any]:
    data = packet(p, persona)
    raw = ask(
        agent,
        "blind reviewer",
        data["instruction"],
        data,
        Assessment.model_json_schema(),
    )
    items = Assessment.model_validate_json(raw).findings
    allowed = set(data["responses"])
    if any(f.target not in allowed for f in items):
        raise ValueError("Unexpected target in blinded output")
    return manage(
        p,
        "record_redteam",
        {
            "findings": [
                {
                    **f.model_dump(),
                    "finding_id": "F" + uuid4().hex,
                    "persona": data["persona"],
                }
                for f in items
            ]
        },
    )


def suggest(agent: Agent, selected: str, instruction: str) -> str:
    raw = ask(
        agent,
        "copy editor",
        "Revise only the supplied selection. Preserve factual claims.",
        {"selection": selected, "author_instruction": instruction},
        Suggestion.model_json_schema(),
    )
    return Suggestion.model_validate_json(raw).replacement
