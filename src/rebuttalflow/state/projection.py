from datetime import datetime
from typing import Literal

from pydantic import Field

from rebuttalflow.models.feedback import AdvisorComment, RedTeamFinding
from rebuttalflow.models.issue import Issue
from rebuttalflow.models.metric import MetricCard
from rebuttalflow.models.recon import ReferenceRecon
from rebuttalflow.models.response import ResponseDraft
from rebuttalflow.models.review import FollowUp, ReviewSnapshot
from rebuttalflow.models.workspace import Key, Record
from rebuttalflow.state.machines import (
    validate_followup,
    validate_issue,
    validate_review,
)


class Changes(Record):
    review: ReviewSnapshot | None = None
    followups: dict[Key, FollowUp] = Field(default_factory=dict)
    issues: dict[Key, Issue] = Field(default_factory=dict)
    refs: dict[Key, ReferenceRecon] = Field(default_factory=dict)
    metrics: dict[Key, MetricCard] = Field(default_factory=dict)
    drafts: dict[Key, ResponseDraft] = Field(default_factory=dict)
    comments: dict[Key, AdvisorComment] = Field(default_factory=dict)
    redteam: dict[Key, RedTeamFinding] = Field(default_factory=dict)


class StateEvent(Record):
    schema_version: Literal["2.0"] = "2.0"
    event_id: str
    sequence: int
    action: str
    at: datetime
    changes: Changes


class Projection(Changes):
    event_count: int = 0

    def apply(self, e: StateEvent) -> None:
        if e.sequence != self.event_count + 1 or (e.action == "init") != (
            self.event_count == 0
        ):
            raise ValueError("Invalid event sequence")
        d = e.changes
        if d.review is not None:
            if self.event_count:
                raise ValueError("Review snapshot is immutable")
            validate_review(d.review)
            self.review = d.review
        for key, item in d.issues.items():
            validate_issue(
                item, self.issues.get(key), self.review, self.followups.values()
            )
        for key, note in d.followups.items():
            if key in self.followups or key != note.note_id:
                raise ValueError("Conflicting or duplicate follow-up ID")
            validate_followup(note, self.review)
        self.followups.update(d.followups)
        for records, attr in (
            (d.issues, "id"),
            (d.metrics, "metric_id"),
            (d.refs, "ref_id"),
            (d.drafts, "target"),
            (d.comments, "comment_id"),
            (d.redteam, "finding_id"),
        ):
            if any(key != getattr(value, attr) for key, value in records.items()):
                raise ValueError("Record key mismatch")
        self.issues.update(d.issues)
        self.metrics.update(d.metrics)
        self.refs.update(d.refs)
        self.drafts.update(d.drafts)
        self.comments.update(d.comments)
        self.redteam.update(d.redteam)
        self.event_count = e.sequence
