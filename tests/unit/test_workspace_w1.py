import hashlib
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from rebuttalflow.controller.domain import Domain
from rebuttalflow.controller.project import StateError
from rebuttalflow.models.evidence import Evidence
from rebuttalflow.models.issue import Issue
from rebuttalflow.state.impact import analyze_impact
from rebuttalflow.state.snapshot import replay
from rebuttalflow.state.staleness import evaluate_staleness


def test_models_reject_false_provenance_and_unexplained_disposition(issue_data):
    with pytest.raises(ValidationError):
        Evidence(
            evidence_id="E001",
            metrics={},
            provenance_kind="external_import",
            task_id="T1",
            protocol_hash="sha256:" + "0" * 64,
        )
    with pytest.raises(ValidationError):
        Issue(**issue_data, disposition="not_addressed")


def test_gate_transaction_and_external_impact(project, issues, issue_data, tmp_path):
    issues.create(
        {**issue_data, "id": "R3", "review_id": "R3"}, actor="author", reason="second"
    )
    domain = Domain(project)
    ids = ["R2-W1", "R3"]
    domain.propose(
        "cluster",
        {"cluster_id": "CL1", "issue_ids": ids, "title": "Scale", "summary": "Both"},
        0,
        "agent:p",
        "plan",
    )
    domain.propose(
        "strategy",
        {
            "strategy_id": "S1",
            "issue_ids": ids,
            "cluster_id": "CL1",
            "strategy_type": "analysis",
            "rationale": "Use table",
            "expected_outcome": "Check limits",
        },
        0,
        "agent:p",
        "plan",
    )
    log = project.workspace.log
    before = log.read_bytes()
    batch = {"clusters": {"CL1": 1}, "strategies": {"S1": 1}}
    for data, actor, code in [
        (batch, "agent:p", 5),
        ({**batch, "strategies": {"S1": 2}}, "human:p", 3),
    ]:
        with pytest.raises(StateError) as exc:
            domain.confirm_plan_batch(data, actor, "reviewed")
        assert exc.value.exit_code == code and log.read_bytes() == before
    domain.confirm_plan_batch(batch, "human:p", "reviewed")
    assert len(log.read_bytes().splitlines()) == len(before.splitlines()) + 1
    assert issues.show("R3").active_strategy_id == "S1"
    file = tmp_path / "cluster.csv"
    file.write_bytes(b"seed,gain\r\n1,-2\r\n")
    ev = domain.record_external_result(
        file, ["R3"], "human:p", "cluster", expected_version=0
    )
    assert not ev.protocol_hash and not ev.source_run_ids and ev.task_id is None
    assert (
        ev.external_source.file_sha256
        == "sha256:" + hashlib.sha256(file.read_bytes()).hexdigest()
    )
    s = replay(log)
    report = analyze_impact(s, "evidence", ev.evidence_id)
    assert report.affected_reviewers == ["R3", "reviewer_2"]
    assert report == analyze_impact(replay(log), "evidence", ev.evidence_id)
    assert evaluate_staleness(s) == evaluate_staleness(replay(log))


def test_legacy_migrate_rebuild(project):
    cfg = project.workspace.root / "config.yaml"
    old_config = yaml.safe_load(cfg.read_bytes())
    old_config.pop("project_id")
    old_config.pop("created_at")
    cfg.write_text(yaml.safe_dump(old_config))
    (project.workspace.root / "project.json").unlink()
    log = project.workspace.log
    historical = (
        Path(__file__).parents[1] / "fixtures/phase0_audited.jsonl"
    ).read_bytes()
    log.write_bytes(historical)
    project.rebuild()
    domain = Domain(project)
    preview = domain.migrate(dry_run=True)
    assert (
        len(preview["created"]) == 1
        and not (project.workspace.root / "project.json").exists()
    )
    assert log.read_bytes() == historical
    assert domain.migrate() == {**preview, "dry_run": False}
    after = log.read_bytes()
    domain.migrate()
    assert log.read_bytes() == after and after.startswith(historical)
    assert replay(log).get_issue("R2-W1").status == "audited"


def test_reference_guards_and_proposal_schema(project, issues, issue_data):
    domain = Domain(project)
    st = {
        "strategy_id": "S1",
        "issue_ids": ["R2-W1"],
        "strategy_type": "writing",
        "rationale": "Explain",
        "expected_outcome": "Clear",
    }
    log = project.workspace.log
    before = log.read_bytes()
    for extra in [
        {"issue_ids": ["missing"]},
        {"existing_evidence_refs": ["evidence:E999"]},
        {"linked_task_ids": ["T999"]},
        {"cluster_id": "missing"},
        {"status": "confirmed"},
        {
            "human_decision": {
                "actor": "human:a",
                "decided_at": "2026-01-01T00:00Z",
                "reason": "Spoof",
            }
        },
    ]:
        with pytest.raises(StateError):
            domain.propose("strategy", {**st, **extra}, 0, "agent:p", "test")
    for kind, data in [
        ("strategy", st),
        (
            "cluster",
            {
                "cluster_id": "C",
                "summary": "shared",
                "title": "title",
                "issue_ids": ["R2-W1"],
            },
        ),
        (
            "manuscript_change",
            {"change_id": "M", "issue_ids": ["R2-W1"], "summary": "note"},
        ),
    ]:
        with pytest.raises(ValidationError):
            domain.propose(
                kind, {**data, "unregistered_field": 1}, 0, "agent:p", "test"
            )
    for extra in [
        {"build_id": "none"},
        {"strategy_ids": ["S999"]},
        {"claim_ids": ["C999"]},
    ]:
        with pytest.raises(StateError):
            domain.propose(
                "manuscript_change",
                {"change_id": "M", "issue_ids": ["R2-W1"], "summary": "edit", **extra},
                0,
                "agent:p",
                "test",
            )
    assert log.read_bytes() == before


def test_new_project_seed_and_recoverable_metadata(project):
    domain = Domain(project)
    log = project.workspace.log
    old = domain.show_project()
    assert old.version == 1 and log.read_bytes() == b""
    assert (
        old == domain.show_project()
        and not project.workspace.root.joinpath("strategies").exists()
    )
    with pytest.raises(ValidationError):
        domain.update_project({"paths": {}}, 1, "human:a", "No duplicate config")
    new = domain.update_project(
        {"adoption_mode": "audit_only", "paper_title": "Paper"},
        1,
        "human:a",
        "Metadata",
    )
    assert new.project_id == old.project_id and new.created_at == old.created_at
    path = project.workspace.root / "project.json"
    path.unlink()
    with pytest.raises(StateError, match="rebuild"):
        domain.show_project()
    project.rebuild()
    assert type(old).model_validate_json(path.read_bytes()) == new and new.version == 2


def test_changed_protocol_from_replayed_source(lab, attempt):
    from rebuttalflow.controller.evidence_ctrl import EvidenceController
    from rebuttalflow.inner_loop.evidence import assess
    from rebuttalflow.models.claim import ClaimRecord
    from rebuttalflow.models.response import RegisteredDraft

    attempt("T1")
    e = EvidenceController(lab.project).validate("T1", assess, lab.user)
    s = replay(lab.project.workspace.log)
    s.research.claims["C001"] = ClaimRecord(
        claim_id="C001",
        statement="Scope",
        paper_location="text",
        claim_type="empirical",
        supporting_evidence_ids=[e.evidence_id],
        version=1,
        confidence_status="pending",
    )
    s.outer.drafts["D"] = RegisteredDraft(
        block_id="D",
        target_reviewer="general",
        issue_ids=["R2-W1"],
        draft_path="drafts/test.md",
        version=1,
        text="Test",
        claim_ids=["C001"],
    )
    t = s.tasks.items["T1"]
    for changes in [
        {"protocol_version": t.protocol_version + 1},
        {"protocol_hash": "sha256:" + "0" * 64},
    ]:
        s.tasks.items["T1"] = t.model_copy(update=changes)
        result = evaluate_staleness(s)
        assert {
            (i.entity_type, i.entity_id)
            for i in result.items
            if i.reason == "protocol_superseded"
        } == {("claim", "C001"), ("evidence", e.evidence_id), ("response_block", "D")}
        assert s.research.evidence[e.evidence_id].validation_status == "validated"
    s.tasks.items["T1"] = t
    assert not [
        i for i in evaluate_staleness(s).items if i.reason == "protocol_superseded"
    ]
