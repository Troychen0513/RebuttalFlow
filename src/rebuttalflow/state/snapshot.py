"""Deterministic Phase 0 event reducer; snapshots are replaceable projections."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, Field, ValidationError

from rebuttalflow.models.approval import Ticket
from rebuttalflow.models.dispatch import AgentDispatchRecord
from rebuttalflow.models.events import StateEvent
from rebuttalflow.models.issue import Issue, IssueStatus
from rebuttalflow.models.run import RunManifest
from rebuttalflow.state.atomic_io import atomic_write
from rebuttalflow.state.errors import StateError, invalid_schema
from rebuttalflow.state.event_log import corrupt, read_events
from rebuttalflow.state.experiment import ExperimentChange, TaskRecord
from rebuttalflow.state.machines import PAUSED, check_issue
from rebuttalflow.state.outer import Change, OuterState, VersionedIssue
from rebuttalflow.state.research import ResearchChange, ResearchState

T = TypeVar("T", bound=BaseModel)


class Snapshot(BaseModel, Generic[T], extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    last_event_id: str | None = None
    items: dict[str, T] = Field(default_factory=dict)


@dataclass
class Projection:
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
        self.issues.last_event_id = event.event_id
        self.event_count += 1
        return result


def replay(log: Path) -> Projection:
    state = Projection()
    for line, event in enumerate(read_events(log), 1):
        try:
            if event.entity_type == "outer_loop":
                apply_outer(state, event)
            elif event.entity_type == "task":
                apply_experiment(state, event)
            elif event.entity_type == "research":
                apply_research(state, event)
            elif event.entity_type == "approval":
                apply_approval(state, event)
            else:
                state.apply(event)
        except ValidationError as exc:
            raise corrupt(
                log, line, invalid_schema(exc, "event.payload").reason
            ) from exc
        except (StateError, ValueError, KeyError, IndexError) as exc:
            raise corrupt(log, line, str(exc)) from exc
    return state


def apply_research(s: Projection, event: StateEvent) -> ResearchChange:
    change = ResearchChange.model_validate(event.payload)
    if (
        event.old_state != s.research.last_event_id
        or event.new_state != change.operation
        or event.action != "update"
    ):
        raise ValueError("inconsistent research event envelope")
    change.apply(s.research, s.tasks.items, s.runs.items, event.actor)
    if change.dispatch:
        d = change.dispatch
        if d.dispatch_id in s.dispatches.items or d.target_entity_type != "workflow":
            raise ValueError("invalid workflow dispatch")
        s.dispatches.items[d.dispatch_id] = d
        s.dispatches.last_event_id = event.event_id
    if change.evidence and change.operation == "validate":
        e = change.evidence
        for key in e.issue_ids:
            issue = s.get_issue(key)
            s.issues.items[key] = issue.model_copy(
                update={
                    "evidence_ids": [*issue.evidence_ids, e.evidence_id],
                    "version": issue.version + 1,
                }
            )
        s.issues.last_event_id = event.event_id
    if (change.evidence or change.claim or change.build) and s.outer.audit:
        revoke_pending(s, event.event_id)
        s.outer.audit = None
        s.outer.last_event_id = event.event_id
        for key, draft in s.outer.drafts.items():
            s.outer.drafts[key] = draft.model_copy(update={"audit_passed": False})
        for key, issue in s.issues.items.items():
            if issue.status == IssueStatus.AUDITED:
                check_issue(issue.status, IssueStatus.DRAFTED)
                s.issues.items[key] = issue.model_copy(
                    update={"status": IssueStatus.DRAFTED, "version": issue.version + 1}
                )
                s.issues.last_event_id = event.event_id
    s.research.last_event_id = event.event_id
    s.event_count += 1
    return change


def apply_experiment(state: Projection, event: StateEvent) -> ExperimentChange:
    change = ExperimentChange.model_validate(event.payload)
    t = change.task
    change.verify(event, state.tasks.items.get(t.task_id), state.runs.items)
    if change.operation == "create":
        for key in set(t.linked_issue_ids):
            issue = state.get_issue(key)
            state.issues.items[key] = issue.model_copy(
                update={
                    "task_ids": [*issue.task_ids, t.task_id],
                    "version": issue.version + 1,
                }
            )
        state.issues.last_event_id = event.event_id
    if change.dispatch:
        d = change.dispatch
        if d.dispatch_id in state.dispatches.items:
            raise ValueError("duplicate dispatch")
        state.dispatches.items[d.dispatch_id] = d
        state.dispatches.last_event_id = event.event_id
    if change.run:
        state.runs.items[change.run.run_id] = change.run
        state.runs.last_event_id = event.event_id
    state.tasks.items[t.task_id] = t
    state.tasks.last_event_id = event.event_id
    state.event_count += 1
    return change


def apply_outer(state: Projection, event: StateEvent) -> Change:
    change = Change.model_validate(event.payload)
    if (
        event.action != "update"
        or event.new_state != change.operation
        or event.old_state != state.outer.last_event_id
    ):
        raise ValueError("inconsistent outer transaction envelope")
    change.apply(state.outer, state.issues.items, event.actor)
    if not (change.audit and change.audit.passed):
        revoke_pending(state, event.event_id)
        state.outer.audit = change.audit  # retain failed findings after revocation
    state.outer.last_event_id = event.event_id
    if change.issues:
        state.issues.last_event_id = event.event_id
    state.event_count += 1
    return change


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


def apply_approval(s: Projection, e: StateEvent) -> None:
    t = Ticket.model_validate(e.payload)
    prev = s.approvals.items.get(t.approval_id)
    prior = prev.status if prev else None
    edges = {
        None: {"ready"},
        "ready": {"reserved", "invalidated"},
        "reserved": {"submitted", "uncertain"},
    }
    if (
        prior != e.old_state
        or e.entity_id != t.approval_id
        or t.status != e.new_state
        or e.action != ("update" if prev else "approve")
        or t.status not in edges.get(prior, set())
    ):
        raise ValueError("invalid approval lifecycle")
    if prev:
        mutable = {
            "status",
            "used",
            "used_at",
            "published_note_id",
            "reserved_at",
            "submitted_at",
        }
        if prev.model_dump(exclude=mutable) != t.model_dump(exclude=mutable) or (
            prev.reserved_at and t.reserved_at != prev.reserved_at
        ):
            raise ValueError("approval binding changed")
    else:
        draft = s.outer.drafts[t.response_block_ids[0]]
        if (
            e.actor != t.approved_by
            or not s.outer.audit
            or not s.outer.audit.passed
            or draft.version != t.draft_version
            or not draft.audit_passed
            or any(s.get_issue(k).status != "audited" for k in draft.issue_ids)
            or any(
                r.response_block_ids == t.response_block_ids
                and r.status != "invalidated"
                for r in s.approvals.items.values()
            )
        ):
            raise ValueError("approval requires a current audited and unreserved draft")
    project_ticket(s, t, e.event_id)
    s.event_count += 1


def stale_snapshots(directory: Path, state: Projection) -> list[str]:
    stale = []
    for name, expected in state.snapshots().items():
        try:
            actual = type(expected).model_validate_json(
                (directory / name).read_bytes(), strict=True
            )
            if (
                actual == expected
                and actual.model_fields_set == type(expected).model_fields.keys()
            ):
                continue
        except (FileNotFoundError, ValidationError):
            pass
        stale.append(name)
    return stale


def write_snapshot(path: Path, snapshot: BaseModel) -> None:
    atomic_write(path, snapshot.model_dump_json(indent=2) + "\n")


def clean_temp_files(directory: Path) -> None:
    for path in directory.glob("*.tmp"):
        path.unlink()
