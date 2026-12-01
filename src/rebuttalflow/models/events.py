from datetime import UTC
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, Field, JsonValue

Text = Annotated[str, Field(pattern=r"\S")]


class StateEvent(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    event_id: Text
    timestamp: Annotated[AwareDatetime, AfterValidator(lambda t: t.astimezone(UTC))]
    actor: Text
    entity_type: Literal[
        "issue",
        "task",
        "run",
        "evidence",
        "claim",
        "response",
        "approval",
        "outer_loop",
        "research",
        "project",
        "cluster",
        "strategy",
        "manuscript_change",
        "reevaluation",
        "plan",
    ]
    entity_id: Text
    action: Literal["state_transition", "create", "update", "protocol_lock", "approve"]
    old_state: Text | None
    new_state: Text
    reason: Text
    payload: dict[str, JsonValue]
