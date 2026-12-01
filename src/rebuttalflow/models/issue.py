from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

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


class IssueDescription(BaseModel, extra="forbid"):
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


Route = Literal["clarification", "writing", "empirical"]


class TriageItem(IssueDescription):
    response_strategy: Text
    route: Route
    expected_version: int = Field(default=0, ge=0, strict=True)


class TriageProposal(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    snapshot_id: Text
    issues: list[TriageItem] = Field(min_length=1)


class Issue(IssueDescription):
    original_quote: Text = Field(frozen=True)
    source_note_id: Text = Field(frozen=True)
    cluster_id: Text | None = None
    active_strategy_id: Text | None = None
    disposition: (
        Literal[
            "existing_evidence",
            "clarified",
            "new_analysis",
            "new_experiment",
            "partially_addressed",
            "limitation_acknowledged",
            "not_addressed",
        ]
        | None
    ) = None
    disposition_reason: Text | None = None
    task_ids: list[Text] = Field(default_factory=list)
    evidence_ids: list[Text] = Field(default_factory=list)
    response_block_id: Text | None = None
    status: IssueStatus = IssueStatus.NEW
    human_confirmed: bool = False

    @model_validator(mode="after")
    def explained(self) -> Self:
        if (
            self.disposition
            in {"partially_addressed", "limitation_acknowledged", "not_addressed"}
            and not self.disposition_reason
        ):
            raise ValueError("This disposition requires a reason")
        return self
