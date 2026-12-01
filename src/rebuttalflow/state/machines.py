"""Pure transition guards. Only controllers may commit their results."""

import re
from collections.abc import Collection, Mapping

from rebuttalflow.models.evidence import Evidence, EvidenceStatus
from rebuttalflow.models.issue import IssueStatus
from rebuttalflow.models.run import RunStatus
from rebuttalflow.models.task import TaskSpec, TaskStatus
from rebuttalflow.state.errors import StateError


class InvalidStateTransitionError(StateError):
    def __init__(self, entity: str, old: str, new: str, fix: str):
        super().__init__(
            "invalid_transition",
            f"{entity}.status",
            f"Cannot transition {old} -> {new}",
            fix,
            3,
        )


def _guard(entity: str, old: str, new: str, allowed: Collection[str]) -> None:
    if new not in allowed:
        raise InvalidStateTransitionError(
            entity,
            old,
            new,
            f"Choose one of: {', '.join(sorted(allowed))}."
            if allowed
            else "This state is terminal.",
        )


ISSUE_PATH = (
    IssueStatus.NEW,
    IssueStatus.TRIAGED,
    IssueStatus.PLANNED,
    IssueStatus.IN_PROGRESS,
    IssueStatus.EVIDENCE_READY,
    IssueStatus.DRAFTED,
    IssueStatus.AUDITED,
    IssueStatus.APPROVED,
    IssueStatus.SUBMITTED,
    IssueStatus.CLOSED,
)
PAUSED = {IssueStatus.BLOCKED, IssueStatus.NEEDS_HUMAN_REVIEW}


def check_issue(
    old: IssueStatus,
    new: IssueStatus,
    *,
    resume_from: IssueStatus | None = None,
    registered_draft: bool = False,
) -> None:
    allowed = set[IssueStatus]()
    if registered_draft and old in {
        IssueStatus.TRIAGED,
        IssueStatus.PLANNED,
        IssueStatus.IN_PROGRESS,
    }:
        allowed.add(IssueStatus.DRAFTED)
    if old not in {IssueStatus.CLOSED, IssueStatus.REJECTED}:
        allowed.update(PAUSED | {IssueStatus.REJECTED})
    if old in ISSUE_PATH[:-1]:
        allowed.add(ISSUE_PATH[ISSUE_PATH.index(old) + 1])
    if old in PAUSED:
        allowed.update({IssueStatus.TRIAGED, IssueStatus.PLANNED})
        if resume_from is not None and resume_from in ISSUE_PATH[:-1]:
            allowed.add(resume_from)
    if old in {IssueStatus.DRAFTED, IssueStatus.AUDITED}:
        allowed.update({IssueStatus.IN_PROGRESS, IssueStatus.DRAFTED})
    if old == IssueStatus.APPROVED:
        allowed.add(IssueStatus.DRAFTED)
    allowed.discard(old)
    _guard("issue", old, new, allowed)


_TASK_EDGES: dict[str, set[str]] = {
    "draft": {"validated"},
    "validated": {"protocol_locked"},
    "protocol_locked": {"queued"},
    "queued": {"running"},
    "running": {"completed", "failed", "timed_out", "aborted", "needs_human_review"},
    "failed": {"queued", "needs_human_review"},
    "needs_human_review": {"draft"},
}


def check_task(
    task: TaskSpec,
    new: TaskStatus,
    *,
    approval_recorded: bool = False,
    locked_hash: str | None = None,
    retries_used: int | None = None,
    engineering_error: bool = False,
    requires_review: bool = False,
    next_protocol_version: int | None = None,
    cancelled: bool = False,
) -> None:
    old = task.status
    allowed = set(_TASK_EDGES.get(old, set()))
    if requires_review and old in {"protocol_locked", "queued"}:
        allowed.add("needs_human_review")
    if cancelled and old == "queued":
        allowed.add("aborted")
    _guard("task", old, new, allowed)
    if new == TaskStatus.PROTOCOL_LOCKED:
        if task.human_approval.required_before_protocol_lock and not approval_recorded:
            raise InvalidStateTransitionError(
                "task", old, new, "Record the required human approval."
            )
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", locked_hash or ""):
            raise InvalidStateTransitionError(
                "task", old, new, "Supply the computed canonical protocol hash."
            )
    if (
        old == TaskStatus.FAILED
        and new == TaskStatus.QUEUED
        and (
            requires_review
            or not engineering_error
            or retries_used is None
            or not 0 <= retries_used < task.budget.max_retries
        )
    ):
        raise InvalidStateTransitionError(
            "task",
            old,
            new,
            "Check retry budget and engineering-error eligibility; request human review.",
        )
    if new == TaskStatus.DRAFT and next_protocol_version != task.protocol_version + 1:
        raise InvalidStateTransitionError(
            "task", old, new, "Increment protocol_version before revising the protocol."
        )


def check_run(old: RunStatus, new: RunStatus) -> None:
    edges = {
        "created": {"preparing"},
        "preparing": {"running"},
        "running": {
            "succeeded",
            "failed",
            "timed_out",
            "aborted",
            "needs_human_review",
        },
    }
    _guard("run", old, new, edges.get(old, set()))


DOMAIN_EDGES = {
    "cluster": {
        "proposed": {"confirmed", "archived"},
        "confirmed": {"merged", "split", "archived"},
    },
    "strategy": {
        "proposed": {"confirmed", "rejected"},
        "confirmed": {"in_progress", "needs_revision", "completed", "superseded"},
        "in_progress": {"needs_revision", "completed", "superseded"},
        "completed": {"superseded"},
        "needs_revision": {"superseded"},
    },
    "manuscript_change": {
        "proposed": {"applied"},
        "applied": {"compiled", "stale", "reverted"},
        "compiled": {"verified", "stale", "reverted"},
        "verified": {"stale", "reverted"},
        "stale": {"applied", "reverted"},
    },
    "reevaluation": {"proposed": {"confirmed", "rejected"}},
}


def check_domain(kind: str, old: str, new: str, actor: str) -> None:
    _guard(kind, old, new, DOMAIN_EDGES[kind].get(old, set()))
    if not (actor.startswith("human:") and actor[6:].strip()):
        raise StateError(
            "human_required",
            "actor",
            "Decision requires a named human",
            "Submit a proposal for review.",
            5,
        )


def check_evidence(
    evidence: Evidence,
    new: EvidenceStatus,
    *,
    required_checks: Collection[str] = (),
    source_hashes: Mapping[str, str] | None = None,
    replacement_hash: str | None = None,
) -> None:
    old = evidence.validation_status
    edges = {
        "raw": {"validating"},
        "validating": {"validated", "rejected"},
        "validated": {"superseded"},
    }
    _guard("evidence", old, new, edges.get(old, set()))
    if new == EvidenceStatus.VALIDATED:
        if not required_checks or not all(
            evidence.validation_report.get(k) is True for k in required_checks
        ):
            raise InvalidStateTransitionError(
                "evidence", old, new, "Pass every required validation_report check."
            )
        if not source_hashes or any(
            source_hashes.get(i) != evidence.protocol_hash
            for i in evidence.source_run_ids
        ):
            raise InvalidStateTransitionError(
                "evidence", old, new, "Verify the protocol hash for every source run."
            )
    if new == EvidenceStatus.SUPERSEDED and (
        not re.fullmatch(r"sha256:[0-9a-f]{64}", replacement_hash or "")
        or replacement_hash == evidence.protocol_hash
    ):
        raise InvalidStateTransitionError(
            "evidence",
            old,
            new,
            "Identify replacement evidence under a new protocol hash.",
        )
