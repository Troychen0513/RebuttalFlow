"""In-memory replay state; projections are never authoritative."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, Field

from rebuttalflow.models.adaptation import StrategyReevaluation
from rebuttalflow.models.approval import Ticket
from rebuttalflow.models.cluster import IssueCluster
from rebuttalflow.models.dispatch import AgentDispatchRecord
from rebuttalflow.models.events import StateEvent
from rebuttalflow.models.issue import Issue, IssueStatus
from rebuttalflow.models.manuscript import ManuscriptChange
from rebuttalflow.models.project import ProjectManifest
from rebuttalflow.models.run import RunManifest
from rebuttalflow.models.strategy import ResponseStrategy
from rebuttalflow.state.errors import StateError
from rebuttalflow.state.experiment import TaskRecord
from rebuttalflow.state.machines import PAUSED, check_issue
from rebuttalflow.state.outer import OuterState, VersionedIssue
from rebuttalflow.state.research import ResearchState

T = TypeVar("T", bound=BaseModel)


class Snapshot(BaseModel, Generic[T], extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    last_event_id: str | None = None
    items: dict[str, T] = Field(default_factory=dict)


@dataclass
class Projection:
    project: ProjectManifest | None = None
    clusters: Snapshot[IssueCluster] = field(default_factory=Snapshot[IssueCluster])
    strategies: Snapshot[ResponseStrategy] = field(
        default_factory=Snapshot[ResponseStrategy]
    )
    manuscript_changes: Snapshot[ManuscriptChange] = field(
        default_factory=Snapshot[ManuscriptChange]
    )
    reevaluations: Snapshot[StrategyReevaluation] = field(
        default_factory=Snapshot[StrategyReevaluation]
    )
    # Semantic clocks: approval bookkeeping must not refresh draft content.
    marks: dict[tuple[str, str], tuple[int, datetime, str]] = field(
        default_factory=dict
    )
    audit_blocks: set[str] = field(default_factory=set)
    source_scoped_drafts: set[str] = field(default_factory=set)
    external_text: dict[str, str] = field(default_factory=dict)
    diffs: dict[str, str] = field(default_factory=dict)

    def mark(self, kind: str, key: str, e: StateEvent) -> None:
        self.marks[kind, key] = (self.event_count + 1, e.timestamp, e.event_id)

    def seq(self, kind: str, key: str) -> int:
        mark = self.marks.get((kind, key))
        return mark[0] if mark else 0

    research: ResearchState = field(default_factory=ResearchState)
    issues: Snapshot[VersionedIssue] = field(default_factory=Snapshot[VersionedIssue])
    tasks: Snapshot[TaskRecord] = field(default_factory=Snapshot[TaskRecord])
    dispatches: Snapshot[AgentDispatchRecord] = field(
        default_factory=Snapshot[AgentDispatchRecord]
    )
    runs: Snapshot[RunManifest] = field(default_factory=Snapshot[RunManifest])
    approvals: Snapshot[Ticket] = field(default_factory=Snapshot[Ticket])
    event_count: int = 0
    outer: OuterState = field(default_factory=OuterState)

    def snapshots(self) -> dict[str, BaseModel]:
        return {
            "issues.json": self.issues,
            **{
                k + ".json": v
                for k, v in self.domain_snapshots().items()
                if getattr(v, "last_event_id", None)
            },
            **({"research.json": self.research} if self.research.last_event_id else {}),
            "tasks.json": self.tasks,
            **(
                {"dispatches.json": self.dispatches}
                if self.dispatches.last_event_id
                else {}
            ),
            "runs.json": self.runs,
            "approvals.json": self.approvals,
            **({"outer.json": self.outer} if self.outer.last_event_id else {}),
        }

    def domain_snapshots(self) -> dict[str, BaseModel]:
        return {
            "clusters": self.clusters,
            "strategies": self.strategies,
            "manuscript_changes": self.manuscript_changes,
            "reevaluations": self.reevaluations,
        }

    def get_issue(self, issue_id: str) -> VersionedIssue:
        try:
            return self.issues.items[issue_id]
        except KeyError as exc:
            raise StateError(
                "not_found",
                "issue.id",
                f"Unknown issue: {issue_id}",
                "Use issue list to find the identifier.",
            ) from exc

    def apply(self, event: StateEvent) -> VersionedIssue:
        if event.entity_type != "issue" or event.action not in {
            "create",
            "state_transition",
        }:
            raise StateError(
                "unsupported_event",
                "event.action",
                "Unknown Phase 0 event",
                "Use a reader that supports this event.",
            )
        if event.action == "create":
            issue = Issue.model_validate(event.payload)
            if issue.id in self.issues.items:
                raise StateError(
                    "duplicate_id",
                    "issue.id",
                    f"Issue already exists: {issue.id}",
                    "Choose a new identifier.",
                    3,
                )
            if (
                issue.id != event.entity_id
                or issue.status != "new"
                or event.old_state is not None
                or event.new_state != "new"
                or issue.human_confirmed
                or issue.evidence_ids
                or issue.task_ids
                or issue.cluster_id
                or issue.active_strategy_id
                or issue.disposition
                or issue.disposition_reason
                or issue.response_block_id is not None
            ):
                raise StateError(
                    "invalid_create",
                    "event.payload",
                    "Create requires a matching, new, unconfirmed, unlinked issue",
                    "Supply a new issue; use separate operations for lifecycle changes.",
                    2,
                )
            result = VersionedIssue(**issue.model_dump(), version=1)
        else:
            old = self.get_issue(event.entity_id)
            version = event.payload.get("expected_version")
            if (
                set(event.payload) != {"expected_version"}
                or type(version) is not int
                or version < 1
            ):
                raise StateError(
                    "invalid_version",
                    "expected_version",
                    "Expected one positive integer version",
                    "Supply the version reported by issue show.",
                    2,
                )
            if version != old.version or old.status != event.old_state:
                raise StateError(
                    "version_conflict",
                    "issue.version",
                    f"Expected version {version} ({event.old_state}); current version is {old.version} ({old.status})",
                    "Read issue show and re-evaluate the transition against the current version.",
                    3,
                )
            try:
                new = IssueStatus(event.new_state)
            except ValueError as exc:
                raise StateError(
                    "invalid_status",
                    "issue.status",
                    f"Unknown status: {event.new_state}",
                    "Choose one of: " + ", ".join(IssueStatus),
                    2,
                ) from exc
            check_issue(old.status, new, resume_from=old.resume_from)
            if self.outer.last_event_id and new == IssueStatus.AUDITED:
                raise StateError(
                    "workflow_required",
                    "issue.status",
                    "Manual audit after outer-loop activation",
                    "Use the deterministic audit operation.",
                    3,
                )
            if new in {IssueStatus.APPROVED, IssueStatus.SUBMITTED}:
                raise StateError(
                    "approval_required",
                    "issue.status",
                    "A manual issue transition cannot approve or publish a response",
                    "Use approval create for the audited response, then submit with its approval ID.",
                    5,
                )
            resume = (
                (old.resume_from if old.status in PAUSED else old.status)
                if new in PAUSED
                else None
            )
            result = old.model_copy(
                update={
                    "version": version + 1,
                    "status": new,
                    "resume_from": resume,
                    "human_confirmed": old.human_confirmed
                    and new != IssueStatus.NEEDS_HUMAN_REVIEW,
                }
            )
        self.issues.items[result.id] = result
        if event.action == "create":
            self.mark("issue", result.id, event)
        self.issues.last_event_id = event.event_id
        self.event_count += 1
        return result


def project_ticket(s: Projection, record: Ticket, eid: str) -> None:
    """Change the approval and its issue links in the same event projection."""
    s.approvals.items[record.approval_id] = record
    s.approvals.last_event_id = eid
    [key] = record.response_block_ids
    draft = s.outer.drafts[key]
    active = record.status != "invalidated"
    s.outer.drafts[key] = draft.model_copy(
        update={
            "approval_id": record.approval_id if active else None,
            "audit_passed": active and draft.audit_passed,
        }
    )
    s.outer.last_event_id = eid
    if not active:
        s.outer.audit = None
    for issue in list(s.issues.items.values()):
        if issue.response_block_id != key:
            continue
        status = {
            "ready": IssueStatus.APPROVED,
            "invalidated": IssueStatus.DRAFTED,
            "reserved": IssueStatus.NEEDS_HUMAN_REVIEW,
            "uncertain": IssueStatus.NEEDS_HUMAN_REVIEW,
            "submitted": IssueStatus.SUBMITTED,
        }[record.status]
        if status == issue.status or (not active and issue.status != "approved"):
            continue
        if record.status == "submitted":
            # A durable reservation parks the issue even if the writer crashes.
            check_issue(
                issue.status, IssueStatus.APPROVED, resume_from=issue.resume_from
            )
            check_issue(IssueStatus.APPROVED, status)
        else:
            check_issue(issue.status, status)
        s.issues.items[issue.id] = issue.model_copy(
            update={
                "status": status,
                "version": issue.version + 1,
                "resume_from": issue.status
                if status == IssueStatus.NEEDS_HUMAN_REVIEW
                else None,
            }
        )
        s.issues.last_event_id = eid


def revoke_pending(s: Projection, eid: str) -> None:
    for record in list(s.approvals.items.values()):
        if record.status == "ready":
            project_ticket(s, record.model_copy(update={"status": "invalidated"}), eid)
