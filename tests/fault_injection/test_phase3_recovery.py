import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from rebuttalflow.controller.evidence_ctrl import EvidenceController
from rebuttalflow.controller.project import StateError
from rebuttalflow.controller.responses import AuditInput
from rebuttalflow.controller.reviews import Reviews
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.inner_loop.evidence import assess
from rebuttalflow.models.issue import TriageProposal
from rebuttalflow.models.response import RegisteredDraft
from rebuttalflow.models.review import ArchiveEntry
from rebuttalflow.orchestrator.task_flow import TaskFlow
from rebuttalflow.orchestrator.workflow import WorkflowRunner
from rebuttalflow.outer_loop.linters import check


@pytest.mark.parametrize("kind", ["no_file", "missing_seed", "nan"])
def test_fi05_clean_exit_is_not_valid_evidence(lab, attempt, kind):
    run = attempt("T1", kind=kind)
    assert run.exit_code == 0 and run.status == "succeeded"
    assert (
        json.loads((lab.path / "runs" / run.run_id / "manifest.json").read_text())[
            "status"
        ]
        == "succeeded"
    )
    ev = EvidenceController(lab.project).validate("T1", assess, lab.user)
    assert (
        ev.source_run_ids == [run.run_id]
        and ev.validation_status == "rejected"
        and ev.validation_report["diagnostics"]
    )
    draft = RegisteredDraft(
        block_id="b",
        target_reviewer="general",
        issue_ids=["R2-W1"],
        draft_path="drafts/general_response.md",
        version=1,
        text="See E001.",
    )
    entry = ArchiveEntry(
        snapshot_id="snapshot_20261129_120000",
        fetched_at="2026-11-29T12:00:00Z",
        forum_id="f",
        source="local",
        note_hashes={},
        raw_hash="raw",
        rules_hash="rules",
        reviewers={},
    )
    report = check(
        AuditInput(
            lab.cfg.venue,
            entry,
            {},
            [draft],
            {"b": draft.text},
            {"E001": ev},
            strict_research=True,
        )
    )
    assert any(
        f.rule == "evidence_ref_linter" and f.level == "FAIL" and "E001" in f.message
        for f in report.findings
    )


def test_fi01_interrupted_external_proposal_requires_review(golden):
    fake = Path(golden.validate_config().agents.binaries["mock"])
    fake.write_text("#!/bin/sh\nprintf '{' > proposal.json\nexit 73\n")
    run = WorkflowRunner(golden, Intent("controller", "Recover a worker failure"))
    fix = Path(__file__).parents[1] / "fixtures/golden_rebuttal"
    with pytest.raises(StateError, match="failed") as exc:
        run.execute(local=fix / "reviews.json")
    assert exc.value.exit_code == 5
    golden.rebuild()
    with golden.session() as s:
        assert not s.issues.items and len(s.dispatches.items) == 1
        snapshot = s.outer.reviews[-1].snapshot_id
    with pytest.raises(StateError, match="failed"):
        run.execute(resume=True)
    raw = yaml.safe_load((fix / "triage.yaml").read_text())
    Reviews(golden).triage(
        TriageProposal.model_validate({**raw, "snapshot_id": snapshot}),
        "human:test",
        "Reviewed the replacement proposal",
    )
    with pytest.raises(StateError, match="issue confirm"):
        run.execute(resume=True)
    assert len(list((golden.workspace.root / "dispatches").iterdir())) == 1


def test_fi01_exit_between_commit_and_next_checkpoint(golden, tmp_path):
    # Kill the coordinator after a durable triage commit, before it can report the gate.
    src = Path(__file__).parents[1] / "fixtures/golden_rebuttal/reviews.json"
    script = """
import os,sys
from pathlib import Path
from rebuttalflow.controller.reviews import Reviews
from rebuttalflow.controller.project import Project
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.orchestrator.workflow import WorkflowRunner
from rebuttalflow.orchestrator.task_flow import TaskFlow
owner,method=(Reviews,"triage") if sys.argv[3]=="triage" else (TaskFlow,"run")
original=getattr(owner,method)
def interrupted(self,*args,**kwargs):
    original(self,*args,**kwargs)
    os._exit(73)
setattr(owner,method,interrupted)
WorkflowRunner(Project(Path(sys.argv[1])),Intent("controller","FI-01")).execute(local=Path(sys.argv[2]))
"""
    proc = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path), str(src), "triage"],
        timeout=20,
        check=False,
    )
    assert proc.returncode == 73
    state = golden.workspace.state
    original = {p: p.read_bytes() for p in state.glob("*.json")}
    for p in original:
        p.unlink()
    cmd = [
        str(Path(sys.executable).with_name("rebuttal")),
        "--project-dir",
        str(tmp_path),
        "--json",
    ]
    subprocess.run(
        [*cmd, "state", "rebuild"], check=True, capture_output=True, timeout=20
    )
    assert all(p.read_bytes() == raw for p, raw in original.items())

    def events():
        return [
            json.loads(line)
            for line in (state / "events.jsonl").read_text().splitlines()
        ]

    before = events()
    resumed = subprocess.run(
        [*cmd, "workflow", "resume"],
        check=False,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert resumed.returncode == 5 and "issue confirm" in resumed.stderr
    assert events()[: len(before)] == before
    assert [e["new_state"] for e in events()[len(before) :]] == ["checkpoint"]
    assert len(list((golden.workspace.root / "dispatches").iterdir())) == 1

    # Interrupt again immediately after the experiment's terminal event: this is
    # the point where a naive stage counter would launch the same run twice.
    with golden.session() as s:
        issues = list(s.issues.items.values())
    reviews = Reviews(golden)
    for i in issues:
        reviews.confirm(i.id, i.version, "human:test", "Checked the review")
    planning = subprocess.run(
        [*cmd, "workflow", "resume"],
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    assert planning.returncode == 5 and "task approve" in planning.stderr
    [specfile] = (golden.workspace.root / "tasks").glob("*/task_spec.yaml")
    spec = yaml.safe_load(specfile.read_text())
    spec.update(
        hypothesis="Demonstrate recovery",
        acceptance_criteria=["Preserve all seeds"],
        protocol={
            "dataset": {"name": "toy", "checksum": "v1"},
            "baselines": ["reference"],
            "variables": ["toy_scaling"],
            "seeds": [7, 11, 17],
            "metrics": ["gain"],
            "fixed_variables": ["batch=1"],
        },
    )
    specfile.write_text(yaml.safe_dump(spec))
    flow = TaskFlow(golden)
    flow.approve(
        flow.tasks.get(spec["task_id"]), Intent("human:test", "Approve CPU toy")
    )
    assert (
        subprocess.run(
            [sys.executable, "-c", script, str(tmp_path), str(src), "experiment"],
            timeout=20,
            check=False,
        ).returncode
        == 73
    )
    before = events()
    [run] = (golden.workspace.root / "runs").iterdir()
    manifest = (run / "manifest.json").read_bytes()
    assert json.loads(manifest)["status"] == "succeeded"
    subprocess.run(
        [*cmd, "state", "rebuild"], capture_output=True, check=True, timeout=20
    )
    after = subprocess.run(
        [*cmd, "workflow", "resume"],
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    assert after.returncode == 5 and "evidence verify E001" in after.stderr
    assert [e["new_state"] for e in events()[len(before) :]] == [
        "validate",
        "checkpoint",
    ]
    assert (
        list((golden.workspace.root / "runs").iterdir()) == [run]
        and (run / "manifest.json").read_bytes() == manifest
    )
