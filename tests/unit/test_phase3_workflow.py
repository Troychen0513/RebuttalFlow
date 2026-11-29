import json
from pathlib import Path

import pytest
import yaml

from rebuttalflow.controller.project import StateError
from rebuttalflow.controller.responses import Responses
from rebuttalflow.controller.reviews import Reviews
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.models.issue import TriageProposal
from rebuttalflow.models.response import DraftInput
from rebuttalflow.orchestrator.workflow import WorkflowRunner
from rebuttalflow.outer_loop.ingestion import (
    LocalJsonReviewSource,
    OpenReviewReadOnlyClient,
    fetch,
)
from rebuttalflow.outer_loop.linters import audit, preview
from rebuttalflow.outer_loop.paper import compile_paper

FIX = Path(__file__).parents[1] / "fixtures/golden_rebuttal"


@pytest.mark.parametrize(("code", "status"), [(5, "paused"), (1, "blocked")])
def test_ingestion_checkpoint_and_recovery_from_author_export(
    project, monkeypatch, code, status
):
    cfg = project.validate_config()
    cfg.openreview.forum_id = "paper01"
    (project.workspace.root / "config.yaml").write_text(
        yaml.safe_dump(cfg.model_dump(mode="json"))
    )

    def unavailable(self, forum):
        raise StateError(
            "example", "openreview", "Fetch interrupted", "Import a local export.", code
        )

    monkeypatch.setattr(OpenReviewReadOnlyClient, "fetch", unavailable)
    flow = WorkflowRunner(project, Intent("controller", "offline recovery"))
    with pytest.raises(StateError, match="Fetch interrupted"):
        flow.execute()
    state = flow.ctrl.view()
    wf = state.research.workflow
    assert (wf.stage, wf.status) == ("ingestion", status)
    assert "Import a local export" in wf.next_action
    assert not state.outer.reviews and not state.dispatches.items
    with pytest.raises(StateError, match="Fetch interrupted"):
        flow.execute(resume=True)
    assert flow.ctrl.view().research.workflow.version == wf.version
    fetch(project, LocalJsonReviewSource(FIX / "reviews.json"))
    with pytest.raises(StateError, match="Write the triage proposal"):
        flow.execute(resume=True)


def test_submission_without_visible_official_reviews_never_dispatches(
    project, tmp_path
):
    path = tmp_path / "forum.json"
    data = json.loads((FIX / "reviews.json").read_text())
    data["reviews"] = []
    path.write_text(json.dumps(data))
    flow = WorkflowRunner(project, Intent("controller", "no reviews visible"))
    with pytest.raises(StateError, match="No official reviews") as caught:
        flow.execute(local=path)
    s = flow.ctrl.view()
    assert caught.value.exit_code == 5 and s.research.workflow.stage == "ingestion"
    assert s.outer.reviews and not s.dispatches.items
    path.write_bytes((FIX / "reviews.json").read_bytes())
    with pytest.raises(StateError, match="Write the triage proposal"):
        flow.execute(resume=True)


def test_manual_handoff_and_resume_from_files(golden):
    p = golden
    cfg = p.validate_config()
    cfg.agents.default_adapter = "manual"
    (p.workspace.root / "config.yaml").write_text(
        yaml.safe_dump(cfg.model_dump(mode="json"))
    )
    flow = WorkflowRunner(p, Intent("controller", "manual fixture"))
    with pytest.raises(StateError, match="Start the workflow"):
        flow.execute(resume=True)
    with pytest.raises(StateError, match="Write the triage") as gate:
        flow.execute(local=FIX / "reviews.json", expected_version=0)
    assert gate.value.exit_code == 5
    with p.session() as s:
        checkpoint = s.research.workflow
        [d] = s.dispatches.items.values()
        assert (
            checkpoint.status == "paused"
            and d.adapter == "manual"
            and d.exit_code is None
        )
        snapshot = s.outer.reviews[-1].snapshot_id
    before = p.workspace.log.read_bytes()
    with pytest.raises(StateError, match="Write the triage"):
        flow.execute(resume=True)
    assert p.workspace.log.read_bytes() == before
    with pytest.raises(StateError, match="version"):
        flow.execute(resume=True, expected_version=0)
    raw = yaml.safe_load((FIX / "triage.yaml").read_text())
    raw["snapshot_id"] = snapshot
    Path(d.expected_output_path).write_text(json.dumps(raw))
    with pytest.raises(StateError, match="issue confirm"):
        flow.execute(resume=True, expected_version=checkpoint.version)
    assert len(list((p.workspace.root / "dispatches").iterdir())) == 1
    count = p.rebuild()["events"]
    with pytest.raises(StateError, match="issue confirm"):
        flow.execute(resume=True)
    assert p.rebuild()["events"] == count


def test_recompile_invalidates_passing_audit_without_overwriting_edits(golden):
    p = golden
    u = Intent("human:reviewer", "Reviewed fixture")
    snapshot = fetch(p, LocalJsonReviewSource(FIX / "reviews.json"))
    inp = yaml.safe_load((FIX / "triage.yaml").read_text())
    inp["snapshot_id"] = snapshot["snapshot_id"]
    reviews = Reviews(p)
    for i in reviews.triage(TriageProposal.model_validate(inp), "agent:fake", "triage"):
        reviews.confirm(i.id, i.version, u.actor, u.reason)
    b = compile_paper(p, u)
    data = json.loads((FIX / "draft.json").read_text())
    data.update(
        pdf_hash=b.pdf_sha256,
        no_evidence_reason="We have not measured scaling at larger input sizes.",
    )
    draft = Responses(p).register(DraftInput.model_validate(data), 0, u.actor, u.reason)
    assert audit(p).passed
    path = p.workspace.root / draft.draft_path
    path.write_text("Unregistered user edit")
    compile_paper(p, u)
    assert path.read_text() == "Unregistered user edit"
    with p.session() as s:
        assert not s.outer.audit and all(
            i.status == "drafted" for i in s.issues.items.values()
        )
    with pytest.raises(StateError, match="audit"):
        preview(p)
