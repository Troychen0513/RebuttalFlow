import json
import subprocess
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller.domain import Domain
from rebuttalflow.controller.evidence_ctrl import EvidenceController
from rebuttalflow.controller.project import StateError
from rebuttalflow.controller.responses import Responses
from rebuttalflow.controller.reviews import Reviews
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.models.claim import Claim
from rebuttalflow.models.issue import TriageProposal
from rebuttalflow.models.response import DraftInput
from rebuttalflow.outer_loop.ingestion import LocalJsonReviewSource, fetch
from rebuttalflow.outer_loop.linters import audit
from rebuttalflow.outer_loop.paper import sync_manuscript
from rebuttalflow.state.snapshot import replay

FIX = Path(__file__).parents[1] / "fixtures/golden_rebuttal"


def command(p, *args, code=0):
    r = CliRunner().invoke(
        app, ["--project-dir", str(p.workspace.project_dir), "--json", *args]
    )
    assert r.exit_code == code, (r.output, r.exception)
    return json.loads(r.output)


def triage(p):
    snap = fetch(p, LocalJsonReviewSource(FIX / "reviews.json"))
    data = yaml.safe_load((FIX / "triage.yaml").read_text())
    data["snapshot_id"] = snap["snapshot_id"]
    return Reviews(p).triage(TriageProposal.model_validate(data), "agent:p", "Triage")


def test_two_reviewer_pivot_and_recovery(project, tmp_path):
    p = project
    domain = Domain(p)
    issues = triage(p)
    ids = ["R1-Q1", "R3-W1"]
    cl = {
        "cluster_id": "CL1",
        "title": "Scope",
        "summary": "Two reviewers",
        "issue_ids": ids,
    }
    plan = {
        "strategy_id": "S1",
        "strategy_type": "analysis",
        "issue_ids": ids,
        "cluster_id": "CL1",
        "rationale": "Use existing numbers",
        "expected_outcome": "Gain",
    }
    domain.propose("cluster", cl, 0, "agent:p", "plan")
    domain.propose("strategy", plan, 0, "agent:p", "plan")
    before = p.workspace.log.read_bytes()
    domain.confirm_plan_batch(
        {
            "issues": {i.id: i.version for i in issues},
            "clusters": {"CL1": 1},
            "strategies": {"S1": 1},
        },
        "human:a",
        "Checked quotes and plan",
    )
    assert (
        len(p.workspace.log.read_bytes().splitlines()) == len(before.splitlines()) + 1
    )
    ms = sync_manuscript(
        p,
        "M1",
        "Overleaf: qualify paragraph",
        ids,
        ["S1"],
        None,
        None,
        0,
        "agent:m",
        "sync",
        False,
    )
    assert ms.source_mode == "manual_note" and not ms.base_commit and not ms.build_id
    with pytest.raises(StateError):
        domain.transition(
            "manuscript_change", "M1", "verified", 1, "human:a", "No build"
        )

    def draft(reviewer, strategy, version):
        s = replay(p.workspace.log)
        keys = [i.id for i in s.issues.items.values() if i.review_id == reviewer]
        return Responses(p).register(
            DraftInput(
                block_id=reviewer,
                target_reviewer=reviewer,
                issue_ids=keys,
                issue_versions={k: s.get_issue(k).version for k in keys},
                strategy_ids=[strategy] if strategy else [],
                no_evidence_reason="No broader result.",
                text=f"Revision {version}. No broader result.",
            ),
            version,
            "agent:w",
            "Revise",
        )

    for reviewer in ["R1", "R3", "R2"]:
        draft(reviewer, "S1" if reviewer != "R2" else None, 0)
    EvidenceController(p).mapping(
        Claim(
            claim_id="C001",
            statement="Improves",
            paper_location="Table 2",
            claim_type="empirical",
            confidence_status="hypothesis",
        ),
        0,
        Intent("agent:a", "Map"),
    )
    source = tmp_path / "result.json"
    source.write_text('{"gain":-3}')
    ev = domain.record_external_result(
        source,
        ["R1-Q1"],
        "agent:data",
        "slurm",
        expected_version=0,
        claim_impacts={"C001": "refutes"},
    )
    assert ev.validation_report["local_execution_verified"] is False
    report = command(p, "impact", "evidence", ev.evidence_id)
    hit = {(x["entity_type"], x["entity_id"]) for x in report["impacted_items"]}
    assert {
        ("response_block", "R1"),
        ("response_block", "R3"),
        ("manuscript_change", "M1"),
        ("claim", "C001"),
    } <= hit
    assert ("response_block", "R2") not in hit and report["affected_reviewers"] == [
        "R1",
        "R3",
    ]
    draft("R1", "S1", 1)
    assert domain.impact("evidence", ev.evidence_id).potential_conflicts == [
        "Older response bindings: R3"
    ]
    assert any(
        f.rule == "cross_reviewer_drift" and f.target == "R3" for f in audit(p).findings
    )
    domain.propose(
        "strategy",
        {
            **plan,
            "strategy_id": "S2",
            "strategy_type": "limitation",
            "supersedes_strategy_id": "S1",
        },
        0,
        "agent:p",
        "negative result",
    )
    with pytest.raises(StateError):
        domain.transition(
            "strategy", "S2", "confirmed", 1, "human:a", "Cannot bypass pivot"
        )
    rec = domain.propose_adaptation(
        {
            "reevaluation_id": "A1",
            "strategy_id": "S1",
            "strategy_version": 2,
            "trigger_evidence_ids": [ev.evidence_id],
            "claim_impacts": {"C001": "refutes"},
            "verdict": "needs_strategy_pivot",
            "proposed_strategy_id": "S2",
            "rationale": "Negative gain",
        },
        0,
        "agent:p",
        "Pivot",
    )
    log = p.workspace.log
    before = log.read_bytes()
    command(
        p,
        "adapt",
        "confirm",
        "A1",
        "--actor",
        "agent:p",
        "--reason",
        "no",
        "--expected-version",
        "1",
        code=5,
    )
    command(
        p,
        "adapt",
        "confirm",
        "A1",
        "--actor",
        "human:a",
        "--reason",
        "stale",
        "--expected-version",
        "2",
        code=3,
    )
    assert log.read_bytes() == before and rec.status == "proposed"
    domain.confirm_adaptation("A1", 1, "human:a", "Retain counterexample")
    assert len(log.read_bytes().splitlines()) == len(before.splitlines()) + 1
    s = replay(log)
    assert (
        s.strategies.items["S1"].status == "superseded"
        and s.get_issue(ids[0]).active_strategy_id == "S2"
    )
    assert s.research.claims["C001"].contradicting_evidence_ids == [ev.evidence_id]
    stale = domain.stale()
    assert any(
        i.reason == "strategy_superseded" and i.entity_id == "M1" for i in stale.items
    )
    old_quote = s.get_issue(ids[0]).original_quote
    source.unlink()
    root = p.workspace.root
    files = {
        f: f.read_bytes()
        for pattern in (
            "state/*.json",
            "clusters/*.json",
            "strategies/*.json",
            "manuscript/changes/*.json",
            "reevaluations/*.json",
            "evidence/E001/source.txt",
            "project.json",
        )
        for f in root.glob(pattern)
    }
    for f in files:
        f.unlink()
    before = log.read_bytes()
    command(p, "state", "rebuild")
    assert (
        all(f.read_bytes() == v for f, v in files.items())
        and log.read_bytes() == before
        and stale == domain.stale()
    )
    assert replay(log).get_issue(ids[0]).original_quote == old_quote
    draft("R1", "S2", 2)
    draft("R3", "S2", 1)
    assert not [i for i in domain.stale().items if i.entity_type == "response_block"]


def test_git_and_manual_escape_hatches(project, issues, tmp_path):
    for args in [
        ["init", "-q"],
        ["config", "user.name", "Test"],
        ["config", "user.email", "test@local"],
    ]:
        subprocess.run(["git", *args], cwd=tmp_path, check=True)
    (tmp_path / "notes.tex").write_text("Original\n")
    subprocess.run(["git", "add", "notes.tex"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "base"], cwd=tmp_path, check=True)
    (tmp_path / "notes.tex").write_text("Limited to dataset A\n")
    result = command(
        project,
        "manuscript",
        "sync",
        "M1",
        "--summary",
        "Limit",
        "--issue",
        "R2-W1",
        "--actor",
        "agent:paper",
        "--base",
        "HEAD",
    )
    diff = project.workspace.root / result["diff_ref"]
    assert (
        result["changed_paths"] == ["notes.tex"]
        and "+Limited to dataset A" in diff.read_text()
    )
    diff.unlink()
    command(project, "state", "rebuild")
    assert diff.is_file()
    raw = tmp_path / "bad.json"
    raw.write_text('{"score":-1,"score":1}')
    command(
        project,
        "evidence",
        "import",
        "--file",
        str(raw),
        "--issue",
        "R2-W1",
        "--actor",
        "agent:data",
        code=2,
    )


def test_migration_real_triage_and_terminal_cluster(project):
    triage(project)
    domain = Domain(project)
    log = project.workspace.log
    before = log.read_bytes()
    view = domain.list("cluster")
    plan = command(project, "project", "migrate", "--dry-run")
    assert (
        plan["created"]
        and log.read_bytes() == before
        and not list(project.workspace.state.glob("clusters.json"))
    )
    assert command(project, "project", "migrate")["created"] == plan["created"]
    assert not domain.migrate()["created"] and log.read_bytes().startswith(before)
    migrated = domain.list("cluster")
    assert migrated == view and len(domain.list("strategy")) == 5
    key = migrated[0].cluster_id
    domain.transition("cluster", key, "confirmed", 1, "human:test", "Reviewed group")
    domain.transition("cluster", key, "split", 2, "human:test", "Keep separate")
    assert all(
        i.cluster_id is None and i.original_quote
        for i in replay(log).issues.items.values()
    )


def test_review_revision_only_marks_affected_note(project, tmp_path):
    issues = triage(project)
    dm = Domain(project)
    dm.confirm_plan_batch(
        {"issues": {i.id: i.version for i in issues}}, "human:a", "checked"
    )
    dm.propose(
        "strategy",
        {
            "strategy_id": "S",
            "issue_ids": ["R1-Q1"],
            "strategy_type": "clarification",
            "rationale": "Question",
            "expected_outcome": "Answer",
        },
        0,
        "agent:p",
        "plan",
    )
    dm.transition("strategy", "S", "confirmed", 1, "human:a", "plan")
    state = replay(project.workspace.log)
    Responses(project).register(
        DraftInput(
            block_id="D",
            target_reviewer="R1",
            issue_ids=["R1-Q1"],
            issue_versions={"R1-Q1": state.get_issue("R1-Q1").version},
            strategy_ids=["S"],
            text="Answer.",
        ),
        0,
        "author",
        "draft",
    )
    raw = json.loads((FIX / "reviews.json").read_bytes())
    note = raw["reviews"][0]
    note["mdate"] = 12345
    source = tmp_path / "review.json"
    source.write_text(json.dumps(raw))
    change = fetch(project, LocalJsonReviewSource(source))
    rows = {
        (x.entity_type, x.entity_id)
        for x in dm.stale().items
        if x.reason == "review_updated"
    }
    assert {("issue", "R1-Q1"), ("strategy", "S"), ("response_block", "D")} <= rows
    assert ("issue", "R3-W1") not in rows
    assert dm.impact("review_snapshot", change["snapshot_id"]).affected_reviewers == [
        "R1"
    ]


@pytest.mark.parametrize("effect", ["supports", "weakens", "refutes", "inconclusive"])
def test_gate_two_only_for_explicit_adverse_results(project, tmp_path, effect):
    issues = triage(project)
    dm = Domain(project)
    dm.propose(
        "strategy",
        {
            "strategy_id": "S",
            "issue_ids": ["R1-Q1"],
            "strategy_type": "analysis",
            "rationale": "Check",
            "expected_outcome": "Gain",
        },
        0,
        "agent:p",
        "plan",
    )
    dm.confirm_plan_batch(
        {"issues": {i.id: i.version for i in issues}, "strategies": {"S": 1}},
        "human:a",
        "checked",
    )
    EvidenceController(project).mapping(
        Claim(
            claim_id="C001",
            statement="Gain",
            paper_location="Intro",
            claim_type="empirical",
            confidence_status="pending",
        ),
        0,
        Intent("agent:p", "map"),
    )
    src = tmp_path / "data.csv"
    src.write_text("seed,gain\n1,-1\n")
    e = dm.record_external_result(
        src, ["R1-Q1"], "agent:p", expected_version=0, claim_impacts={"C001": effect}
    )
    issue = replay(project.workspace.log).get_issue("R1-Q1")
    Responses(project).register(
        DraftInput(
            block_id="R1",
            target_reviewer="R1",
            issue_ids=[issue.id],
            issue_versions={issue.id: issue.version},
            strategy_ids=["S"],
            evidence_ids=[e.evidence_id],
            text="Source: E001.",
        ),
        0,
        "agent:w",
        "Result",
    )
    findings = audit(project).findings
    assert any(
        f.rule == "evidence_provenance" and "external_import" in f.message
        for f in findings
    )
    assert not any(
        f.rule == "latex_build_linter" and f.level == "FAIL" for f in findings
    )
    assert any(f.rule == "evidence_changed" and f.target == "R1" for f in findings) == (
        effect != "supports"
    )
