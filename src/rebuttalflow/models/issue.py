from typing import Literal

from pydantic import Field

from rebuttalflow.models.workspace import Key, Record

IssueStatus = Literal["open", "in_progress", "drafted", "ready", "deferred"]
ActionType = Literal[
    "pdf_refute", "clarify", "experiment", "citation_diff", "limitation"
]


class Issue(Record):
    id: Key
    reviewer_id: Key
    original_quote: str = Field(frozen=True, min_length=1)
    summary: str
    action_type: ActionType
    status: IssueStatus = "open"
    overlap_group: str | None = None
    pdf_anchor: str | None = None
    roi_score: float = 0
    priority: Literal["must_win", "high", "normal", "low"] = "normal"
    metric_ids: list[Key] = Field(default_factory=list)
    ref_ids: list[Key] = Field(default_factory=list)
    stance_note: str | None = None
