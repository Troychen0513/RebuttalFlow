from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field

Text = Annotated[str, Field(pattern=r"\S")]
Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")]


class ProjectManifest(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    project_id: Text
    paper_title: Text | None = None
    forum_id: Text | None = None
    venue: Text | None = None
    deadline: AwareDatetime | None = None
    adoption_mode: Literal["agent_native", "audit_only", "full_harness"] = (
        "agent_native"
    )
    active_snapshot_id: Text | None = None
    active_workflow_stage: Text | None = None
    created_at: AwareDatetime
    updated_at: AwareDatetime
    version: int = Field(default=1, ge=1, strict=True)
