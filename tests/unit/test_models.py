import pytest
from pydantic import ValidationError

from rebuttalflow.models.approval import ApprovalRecord
from rebuttalflow.models.claim import Claim
from rebuttalflow.models.config import ProjectConfig
from rebuttalflow.models.events import StateEvent
from rebuttalflow.models.evidence import Evidence
from rebuttalflow.models.issue import Issue
from rebuttalflow.models.response import ResponseBlock
from rebuttalflow.models.review import ReviewSnapshot
from rebuttalflow.models.run import RunManifest
from rebuttalflow.models.task import TaskSpec

DIGEST = "sha256:" + "a" * 64
TIME = "2026-11-29T10:00:00+08:00"
TASK = {
    "task_id": "T1",
    "title": "Compare latency",
    "task_type": "empirical",
    "linked_issue_ids": ["R2-W1"],
    "objective": "Measure latency",
    "hypothesis": "Latency decreases",
    "code": {
        "repository": ".",
        "base_commit": "abc",
        "entrypoint": "bench.py",
        "allowed_edit_paths": [],
    },
    "budget": {
        "max_gpu_hours": 0,
        "max_wall_time_minutes": 1,
        "max_retries": 1,
        "max_gpu_memory_gb": 0,
    },
    "acceptance_criteria": ["Report measurement"],
}
EVIDENCE = {
    "evidence_id": "E1",
    "source_run_ids": ["a", "b"],
    "task_id": "T1",
    "protocol_hash": DIGEST,
    "metrics": {},
}


@pytest.mark.parametrize(
    "cls,data,bad",
    [
        (ProjectConfig, {"project_name": "paper"}, {"openreview": {"token": "secret"}}),
        (TaskSpec, TASK, {"hypothesis": None}),
        (
            RunManifest,
            {
                "run_id": "run_20261129_100000_ab",
                "task_id": "T1",
                "protocol_version": 1,
                "protocol_hash": DIGEST,
                "git_commit": "abc",
                "worktree_dirty": False,
                "command": ["true"],
                "environment": {"python": "3.11"},
                "started_at": TIME,
            },
            {"protocol_hash": "bad"},
        ),
        (Evidence, EVIDENCE, {"source_run_ids": []}),
        (
            ApprovalRecord,
            {
                "approval_id": "A1",
                "target_forum": "paper",
                "target_note_type": "response",
                "content_hash": DIGEST,
                "approved_by": "alice",
                "approved_at": TIME,
                "expires_at": "2026-12-01T00:00:00Z",
            },
            {"used": True},
        ),
        (
            Claim,
            {
                "claim_id": "C1",
                "statement": "Measured latency",
                "paper_location": "Table 1",
                "claim_type": "empirical",
                "confidence_status": "untested",
            },
            {"claim_type": "unchecked"},
        ),
        (
            ResponseBlock,
            {
                "block_id": "B1",
                "target_reviewer": "R2",
                "issue_ids": ["R2-W1"],
                "draft_path": "a.md",
                "version": 1,
            },
            {"version": 0},
        ),
        (
            ReviewSnapshot,
            {
                "snapshot_id": "snap",
                "forum_id": "forum",
                "fetched_at": TIME,
                "source": "local",
                "note_hashes": {},
            },
            {"fetched_at": "2026-11-29T10:00:00"},
        ),
        (
            StateEvent,
            {
                "event_id": "evt_example",
                "entity_type": "issue",
                "entity_id": "I",
                "action": "create",
                "old_state": None,
                "new_state": "new",
                "actor": "me",
                "reason": "start",
                "payload": {},
                "timestamp": TIME,
            },
            {"actor": "  "},
        ),
    ],
)
def test_schema_contracts(cls, data, bad):
    obj = cls.model_validate(data)
    assert cls.model_validate_json(obj.model_dump_json()) == obj
    assert obj.schema_version == "1.0"
    if "timestamp" in data:
        assert obj.model_dump(mode="json")["timestamp"] == "2026-11-29T02:00:00Z"
    for override in (bad, {"surprise": 1}, {"schema_version": "2.0"}):
        with pytest.raises(ValidationError):
            cls.model_validate({**data, **override})


def test_issue_quote_and_config_constraints(issue_data):
    assert (
        Issue.model_validate(issue_data).original_quote == issue_data["original_quote"]
    )
    for override in ({"unknown": 0}, {"original_quote": "  "}, {"priority": "urgent"}):
        with pytest.raises(ValidationError):
            Issue.model_validate({**issue_data, **override})
    for section in (
        {"resources": {"max_gpu_hours": -1}},
        {"openreview": {"api_base": "https://user:pw@example.org"}},
    ):
        with pytest.raises(ValidationError):
            ProjectConfig.model_validate({"project_name": "paper", **section})
