from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field

Text = Annotated[str, Field(pattern=r"\S")]
IssueType = Literal[
    "clarification",
    "empirical",
    "theory",
    "writing",
    "limitation",
    "reproducibility",
    "other",
]
Priority = Literal["critical", "high", "medium", "low"]


class IssueStatus(StrEnum):
    NEW = "new"
    TRIAGED = "triaged"
    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    EVIDENCE_READY = "evidence_ready"
    DRAFTED = "drafted"
    AUDITED = "audited"
    APPROVED = "approved"
    SUBMITTED = "submitted"
    CLOSED = "closed"
    BLOCKED = "blocked"
    NEEDS_HUMAN_REVIEW = "needs_human_review"
    REJECTED = "rejected"


class Issue(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    id: Text
    review_id: Text
    source_note_id: Text
    original_quote: Text
    summary: Text
    concern: Text
    assumptions: list[Text] = Field(default_factory=list)
    type: IssueType
    priority: Priority = "medium"
    cluster: Text | None = None
    response_strategy: Text | None = None
    task_ids: list[Text] = Field(default_factory=list)
    evidence_ids: list[Text] = Field(default_factory=list)
    response_block_id: Text | None = None
    status: IssueStatus = IssueStatus.NEW
    human_confirmed: bool = False
