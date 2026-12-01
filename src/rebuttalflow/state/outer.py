"""Replayable, single-event changes spanning issues, review metadata and responses."""

from typing import Literal

from pydantic import BaseModel, Field

from rebuttalflow.models.audit import AuditReport, CriticRecord
from rebuttalflow.models.issue import Issue, IssueStatus, Route
from rebuttalflow.models.response import RegisteredDraft
from rebuttalflow.models.review import ArchiveEntry
from rebuttalflow.state.errors import StateError
from rebuttalflow.state.machines import check_issue


class VersionedIssue(Issue):
    version: int = Field(ge=1)
    resume_from: IssueStatus | None = None
    route: Route | None = None
    source_hash: str | None = None


class OuterState(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    last_event_id: str | None = None
    reviews: list[ArchiveEntry] = Field(default_factory=list)
    drafts: dict[str, RegisteredDraft] = Field(default_factory=dict)
    critiques: list[CriticRecord] = Field(default_factory=list)
    audit: AuditReport | None = None


class Change(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    source_scoped: bool = False
    operation: Literal[
        "fetch", "flag", "triage", "confirm", "register", "audit", "critique"
    ]
    review: ArchiveEntry | None = None
    issues: list[VersionedIssue] = Field(default_factory=list)
    draft: RegisteredDraft | None = None
    audit: AuditReport | None = None
    critique: CriticRecord | None = None

    def apply(
        self, state: OuterState, issues: dict[str, VersionedIssue], actor: str
    ) -> None:
        if (
            self.source_scoped
            and self.operation != "register"
            or (self.review is not None) != (self.operation == "fetch")
            or (self.draft is not None) != (self.operation == "register")
            or (self.audit is not None) != (self.operation == "audit")
            or (self.critique is not None) != (self.operation == "critique")
        ):
            raise ValueError("outer operation does not match its payload")
        if self.operation == "confirm" and not (
            actor.startswith("human:") and actor[6:].strip()
        ):
            raise StateError(
                "human_required",
                "actor",
                "Confirmation requires a named human",
                "Use human:<name> after reviewing the proposal.",
                5,
            )
        if self.review:
            if any(r.snapshot_id == self.review.snapshot_id for r in state.reviews):
                raise ValueError("duplicate snapshot id")
            state.reviews.append(self.review)
        if self.draft:
            prev = state.drafts.get(self.draft.block_id)
            if self.draft.version != (prev.version if prev else 0) + 1:
                raise ValueError("nonconsecutive response version")
            state.drafts[self.draft.block_id] = self.draft
        if self.critique:
            review = self.critique
            draft = state.drafts[review.block_id]
            if (
                draft.version != review.version
                or review.pdf_hash != draft.pdf_hash
                or state.reviews[-1].snapshot_id != review.snapshot_id
                or any(r.dispatch_id == review.dispatch_id for r in state.critiques)
            ):
                raise ValueError("stale or duplicate critic record")
            state.critiques.append(review)
            state.drafts[draft.block_id] = draft.model_copy(
                update={"critic_report_path": f"audits/{review.dispatch_id}.json"}
            )
        for issue in self.issues:
            old = issues.get(issue.id)
            if issue.version != (old.version if old else 0) + 1:
                raise ValueError("nonconsecutive issue version")
            if (
                issue.human_confirmed
                and not (old and old.human_confirmed)
                and self.operation != "confirm"
            ):
                raise ValueError(
                    "human confirmation cannot originate from this operation"
                )
            if old is None:
                if (
                    self.operation != "triage"
                    or issue.status != "triaged"
                    or issue.human_confirmed
                ):
                    raise ValueError("invalid initial triage state")
            elif old.status != issue.status:
                registered = (
                    self.draft is not None
                    and old.human_confirmed
                    and issue.id in self.draft.issue_ids
                )
                check_issue(
                    old.status,
                    issue.status,
                    resume_from=old.resume_from,
                    registered_draft=registered,
                )
            if issue.status == "audited" and not (self.audit and self.audit.passed):
                raise ValueError("audit transition requires passing findings")
            issues[issue.id] = issue
        state.audit = self.audit
        for key, draft in state.drafts.items():
            state.drafts[key] = draft.model_copy(
                update={"audit_passed": bool(self.audit and self.audit.passed)}
            )
