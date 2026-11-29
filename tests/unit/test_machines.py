from itertools import pairwise, product

import pytest
from test_models import DIGEST, EVIDENCE, TASK

from rebuttalflow.models.evidence import Evidence, EvidenceStatus
from rebuttalflow.models.issue import IssueStatus
from rebuttalflow.models.run import RunStatus
from rebuttalflow.models.task import TaskSpec, TaskStatus
from rebuttalflow.state.machines import (
    InvalidStateTransitionError,
    check_evidence,
    check_issue,
    check_run,
    check_task,
)


def test_issue_graph():
    main = [
        "new",
        "triaged",
        "planned",
        "in_progress",
        "evidence_ready",
        "drafted",
        "audited",
        "approved",
        "submitted",
        "closed",
    ]
    edges = set(pairwise(main))
    pauses = {"blocked", "needs_human_review"}
    for old in {*main[:-1], *pauses}:
        edges.update((old, s) for s in pauses | {"rejected"} if s != old)
    edges.update((s, t) for s in pauses for t in ("triaged", "planned", "in_progress"))
    edges.update(
        [
            ("drafted", "in_progress"),
            ("audited", "in_progress"),
            ("audited", "drafted"),
            ("approved", "drafted"),
        ]
    )
    for old, new in product(IssueStatus, repeat=2):
        if (old, new) in edges:
            check_issue(old, new, resume_from=IssueStatus.IN_PROGRESS)
        else:
            with pytest.raises(InvalidStateTransitionError):
                check_issue(old, new, resume_from=IssueStatus.IN_PROGRESS)


def test_run_graph():
    edges = {("created", "preparing"), ("preparing", "running")}
    edges.update(
        ("running", s)
        for s in ("succeeded", "failed", "aborted", "timed_out", "needs_human_review")
    )
    for old, new in product(RunStatus, repeat=2):
        if (old, new) in edges:
            check_run(old, new)
        else:
            with pytest.raises(InvalidStateTransitionError):
                check_run(old, new)


def test_task_graph_and_guards():
    main = ["draft", "validated", "protocol_locked", "queued", "running", "completed"]
    edges = set(pairwise(main))
    edges.update(
        ("running", s) for s in ("failed", "aborted", "timed_out", "needs_human_review")
    )
    edges.update(
        [
            ("failed", "queued"),
            ("failed", "needs_human_review"),
            ("needs_human_review", "draft"),
        ]
    )
    for old, new in product(TaskStatus, repeat=2):
        task = TaskSpec.model_validate({**TASK, "status": old})
        if (old, new) in edges:
            check_task(
                task,
                new,
                approval_recorded=True,
                locked_hash=DIGEST,
                retries_used=0,
                engineering_error=True,
                next_protocol_version=2,
            )
        else:
            with pytest.raises(InvalidStateTransitionError):
                check_task(task, new)
    for old, new, kwargs in [
        ("validated", "protocol_locked", {"locked_hash": DIGEST}),
        ("validated", "protocol_locked", {"approval_recorded": True}),
        ("failed", "queued", {"retries_used": 1, "engineering_error": True}),
        (
            "failed",
            "queued",
            {"retries_used": 0, "engineering_error": True, "requires_review": True},
        ),
        ("needs_human_review", "draft", {"next_protocol_version": 1}),
    ]:
        with pytest.raises(InvalidStateTransitionError):
            check_task(
                TaskSpec.model_validate({**TASK, "status": old}),
                TaskStatus(new),
                **kwargs,
            )


def test_evidence_graph_and_guards():
    edges = {
        ("raw", "validating"),
        ("validating", "validated"),
        ("validating", "rejected"),
        ("validated", "superseded"),
    }
    for old, new in product(EvidenceStatus, repeat=2):
        ev = Evidence.model_validate(
            {**EVIDENCE, "validation_status": old, "validation_report": {"fair": True}}
        )
        if (old, new) in edges:
            check_evidence(
                ev,
                new,
                required_checks=["fair"],
                source_hashes={"a": DIGEST, "b": DIGEST},
                replacement_hash="sha256:" + "b" * 64,
            )
        else:
            with pytest.raises(InvalidStateTransitionError):
                check_evidence(ev, new)
    ev = Evidence.model_validate(
        {
            **EVIDENCE,
            "validation_status": "validating",
            "validation_report": {"fair": True},
        }
    )
    for checks, hashes in [
        ([], {}),
        (["fair"], {"a": DIGEST}),
        (["extra"], {"a": DIGEST, "b": DIGEST}),
        (["fair"], {"a": DIGEST, "b": "other"}),
    ]:
        with pytest.raises(InvalidStateTransitionError):
            check_evidence(
                ev,
                EvidenceStatus.VALIDATED,
                required_checks=checks,
                source_hashes=hashes,
            )
    with pytest.raises(InvalidStateTransitionError):
        check_evidence(
            Evidence.model_validate({**EVIDENCE, "validation_status": "validated"}),
            EvidenceStatus.SUPERSEDED,
            replacement_hash=DIGEST,
        )
