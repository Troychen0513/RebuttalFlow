from typing import Annotated, Literal

from pydantic import BaseModel, Field

Text = Annotated[str, Field(pattern=r"\S")]
Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")]


class ManuscriptChange(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    change_id: Id
    issue_ids: list[Text] = Field(min_length=1)
    claim_ids: list[Text] = Field(default_factory=list)
    strategy_ids: list[Text] = Field(default_factory=list)
    summary: Text
    source_mode: Literal["git_sync", "manual_note", "agent_patch"] = "git_sync"
    base_commit: Text | None = None
    result_commit: Text | None = None
    changed_paths: list[Text] = Field(default_factory=list)
    diff_ref: Text | None = None
    build_id: Text | None = None
    status: Literal[
        "proposed", "applied", "compiled", "verified", "stale", "reverted"
    ] = "proposed"
    version: int = Field(default=1, ge=1, strict=True)
