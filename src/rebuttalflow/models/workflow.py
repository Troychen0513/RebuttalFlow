from typing import Literal

from pydantic import BaseModel, Field


class Workflow(BaseModel, extra="forbid"):
    version: int = Field(default=0, ge=0)
    stage: Literal[
        "ingestion",
        "triage",
        "confirm",
        "planning",
        "coding",
        "experiment",
        "evidence",
        "claims",
        "paper",
        "draft",
        "audit",
        "preview",
    ] = "ingestion"
    status: Literal["new", "running", "paused", "blocked", "complete"] = "new"
    next_action: str = ""
    local_reviews: str | None = None
    with_repair: bool = False
    response_only: bool = False
    author_forum: str | None = None
    author_snapshot: str | None = None
    author_adapter: Literal["claude_code", "codex"] | None = None
    handoffs: dict[str, str] = Field(default_factory=dict)
