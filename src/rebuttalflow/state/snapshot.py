"""Deterministic Phase 0 event reducer; snapshots are replaceable projections."""

from pathlib import Path
from typing import Any

from pydantic import BaseModel, TypeAdapter, ValidationError

from rebuttalflow.models.approval import Ticket
from rebuttalflow.models.events import StateEvent
from rebuttalflow.models.issue import IssueStatus
from rebuttalflow.state.atomic_io import atomic_write
from rebuttalflow.state.domain import (
    DOMAIN_TYPES,
    Command,
    apply_domain,
    invalidate,
    validate_draft_refs,
)
from rebuttalflow.state.errors import StateError, invalid_schema
from rebuttalflow.state.event_log import corrupt, read_events
from rebuttalflow.state.experiment import ExperimentChange, TaskRecord
from rebuttalflow.state.machines import check_issue
from rebuttalflow.state.outer import Change
from rebuttalflow.state.projection import (
    Projection,
    Snapshot,
    project_ticket,
    revoke_pending,
)
from rebuttalflow.state.research import ResearchChange

__all__ = [
    "Projection",
    "Snapshot",
    "apply_approval",
    "apply_experiment",
    "apply_outer",
    "apply_research",
    "clean_temp_files",
    "replay",
    "stale_snapshots",
    "write_snapshot",
]


def replay(log: Path) -> Projection:
    state = Projection()
    for line, event in enumerate(read_events(log), 1):
        try:
            if event.entity_type == "plan" and event.new_state == "propose":
                apply_plan(state, event)
            elif event.entity_type == "outer_loop":
                apply_outer(state, event)
            elif event.entity_type == "task":
                apply_experiment(state, event)
            elif event.entity_type == "research":
                apply_research(state, event)
            elif event.entity_type == "approval":
                apply_approval(state, event)
            elif event.entity_type in DOMAIN_TYPES or (
                event.entity_type == "issue" and event.new_state == "disposition"
            ):
                apply_domain(state, event)
            else:
                state.apply(event)
        except ValidationError as exc:
            raise corrupt(
                log, line, invalid_schema(exc, "event.payload").reason
            ) from exc
        except (StateError, ValueError, KeyError, IndexError) as exc:
            raise corrupt(log, line, str(exc)) from exc
    return state


def apply_plan(s: Projection, event: StateEvent) -> None:
    """Apply only proposals, never decisions. Nested changes share one durable ID."""
    data = TypeAdapter(dict[str, list[dict[str, Any]]]).validate_python(event.payload)
    start = s.event_count
    if set(data) != {"issues", "clusters", "strategies", "tasks"}:
        raise ValueError("Invalid plan proposal fields")
    if data["issues"]:
        change = Change.model_validate(
            {"operation": "triage", "issues": data["issues"]}
        )
        apply_outer(
            s,
            event.model_copy(
                update={
                    "entity_type": "outer_loop",
                    "new_state": "triage",
                    "old_state": s.outer.last_event_id,
                    "payload": change.model_dump(mode="json"),
                }
            ),
        )
    for raw in data["tasks"]:
        s.event_count = start
        task = TaskRecord.model_validate({**raw, "version": 1})
        if (
            task.task_id in s.tasks.items
            or task.protocol_version != 1
            or task.status != "draft"
            or task.worktree_path
            or task.protocol_hash
        ):
            raise StateError(
                "invalid_task",
                task.task_id,
                "Expected a new unlocked draft",
                "Review task list.",
                3,
            )
        change_task = ExperimentChange(operation="create", task=task)
        apply_experiment(
            s,
            event.model_copy(
                update={
                    "entity_type": "task",
                    "entity_id": task.task_id,
                    "action": "create",
                    "old_state": None,
                    "new_state": "draft",
                    "payload": change_task.model_dump(mode="json"),
                }
            ),
        )
    for kind in ("cluster", "strategy"):
        for row in data[{"cluster": "clusters", "strategy": "strategies"}[kind]]:
            s.event_count = start
            cmd = Command(expected_version=row["version"] - 1, data=row)
            apply_domain(
                s,
                event.model_copy(
                    update={
                        "entity_type": kind,
                        "entity_id": row[kind + "_id"],
                        "old_state": str(cmd.expected_version),
                        "payload": cmd.model_dump(mode="json"),
                    }
                ),
            )


    s.event_count = start + 1


def apply_research(s: Projection, event: StateEvent) -> ResearchChange:
    change = ResearchChange.model_validate(event.payload)
    if (
        event.old_state != s.research.last_event_id
        or event.new_state != change.operation
        or event.action != "update"
    ):
        raise ValueError("inconsistent research event envelope")
    prior_evidence = (
        {k: v.version for k, v in s.research.evidence.items()} if change.claim else {}
    )
    change.apply(s.research, s.tasks.items, s.runs.items, event.actor)
    if change.evidence:
        s.mark("evidence", change.evidence.evidence_id, event)
    if change.claim:
        s.mark("claim", change.claim.claim_id, event)
        for k, prior in prior_evidence.items():
            if s.research.evidence[k].version != prior:
                s.mark("evidence", k, event)
    if change.build:
        s.mark("build", change.build.build_id, event)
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
    if change.operation == "revise":
        invalidate(state, event)
    state.tasks.last_event_id = event.event_id
    state.event_count += 1
    return change


def apply_outer(state: Projection, event: StateEvent) -> Change:
    change = Change.model_validate(event.payload)
    if change.draft and (
        change.draft.strategy_ids
        or change.draft.manuscript_change_ids
        or change.draft.disposition_summary
    ):
        validate_draft_refs(state, change.draft)
    if (
        event.action != "update"
        or event.new_state != change.operation
        or event.old_state != state.outer.last_event_id
    ):
        raise ValueError("inconsistent outer transaction envelope")
    if change.review:
        prev = state.outer.reviews[-1].note_hashes if state.outer.reviews else {}
        for note in prev:
            if prev[note] != change.review.note_hashes.get(note):
                state.mark("note", note, event)
        state.mark("review_snapshot", change.review.snapshot_id, event)
    change.apply(state.outer, state.issues.items, event.actor)
    if change.operation in {"triage", "confirm"}:
        for issue in change.issues:
            state.mark("issue", issue.id, event)
    if change.draft:
        state.mark("response_block", change.draft.block_id, event)
        if change.source_scoped:
            state.source_scoped_drafts.add(change.draft.block_id)
        else:
            state.source_scoped_drafts.discard(change.draft.block_id)
    if change.audit:
        state.mark("audit", "workspace", event)
        state.audit_blocks = set(state.outer.drafts)
    if not (change.audit and change.audit.passed):
        revoke_pending(state, event.event_id)
        state.outer.audit = change.audit  # retain failed findings after revocation
    state.outer.last_event_id = event.event_id
    if change.issues:
        state.issues.last_event_id = event.event_id
    state.event_count += 1
    return change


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
    if not prev:
        s.mark("approval", t.approval_id, e)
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
