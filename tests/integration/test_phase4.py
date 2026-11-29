import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest
import yaml
from publish_support import FIX, approve, cli

from rebuttalflow.controller import approval_ctrl
from rebuttalflow.controller.approval_ctrl import Approvals
from rebuttalflow.controller.project import StateError
from rebuttalflow.controller.responses import Responses
from rebuttalflow.controller.reviews import Reviews
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.models.issue import TriageProposal
from rebuttalflow.models.response import DraftInput
from rebuttalflow.outer_loop.ingestion import LocalJsonReviewSource, fetch
from rebuttalflow.outer_loop.linters import check
from rebuttalflow.outer_loop.paper import compile_paper
from rebuttalflow.publisher import transport
from rebuttalflow.publisher.verifier import submit


def test_phase4_cli_and_receipt(reviewed, monkeypatch):
    p = reviewed
    aid = approve(p)
    log = p.workspace.log.read_bytes()
    monkeypatch.setattr(transport, "credential", lambda: pytest.fail("secret read"))
    monkeypatch.setattr(
        transport, "HTTPSConnection", lambda *a, **kw: pytest.fail("network opened")
    )
    preview = cli(p, "--dry-run", "submit", "--approval", aid)
    installed = subprocess.run(
        [
            str(Path(sys.executable).with_name("rebuttal")),
            "--project-dir",
            str(p.workspace.project_dir),
            "--json",
            "submit",
            "--approval",
            aid,
            "--dry-run",
        ],
        check=True,
        text=True,
        capture_output=True,
    )
    assert json.loads(installed.stdout) == preview
    assert p.workspace.log.read_bytes() == log
    assert preview["payload"]["note"]["replyto"] == "paper01"
    sent = []

    def post(payload):
        sent.append(payload)
        return {**payload, "id": "edit1", "note": {**payload["note"], "id": "note1"}}

    ctrl = Approvals(p, check)
    submit(ctrl, aid, post)
    assert sent == [preview["payload"]]
    saved = json.loads((p.workspace.root / f"approvals/{aid}.json").read_text())
    assert saved["published_note_id"] == "note1" and saved["submitted_at"]
    assert saved["payload"] == preview["payload"]
    assert (
        saved["content_hash"]
        == "sha256:"
        + hashlib.sha256(
            preview["payload"]["note"]["content"]["rebuttal"]["value"].encode()
        ).hexdigest()
    )
    (p.workspace.root / f"approvals/{aid}.json").unlink()
    p.rebuild()
    with p.session() as s:
        assert s.approvals.items[aid].used
        assert all(i.status == "submitted" for i in s.issues.items.values())
        assert len(s.outer.critiques) == 2
        assert [r.verdict for r in s.outer.audit.critic_reviews] == ["revise", "accept"]
    assert json.loads((p.workspace.root / f"approvals/{aid}.json").read_text()) == saved
    assert b"OFFLINE_SENTINEL_NOT_A_CREDENTIAL" not in p.workspace.log.read_bytes()
    with pytest.raises(StateError):
        submit(ctrl, aid, post)
    assert len(sent) == 1


def test_expiry_at_exact_boundary_and_target_tampering(reviewed, monkeypatch):
    p = reviewed
    aid = approve(p)
    with p.session() as s:
        t = s.approvals.items[aid]

    class Expired(datetime):
        @classmethod
        def now(cls, tz=None):
            return t.expires_at

    with monkeypatch.context() as m:
        m.setattr(approval_ctrl, "datetime", Expired)
        assert (
            "expired" in cli(p, "submit", "--approval", aid, code=5)["error"]["reason"]
        )
    cfg = p.validate_config()
    cfg.openreview.targets["general"].readers = ["everyone"]
    (p.workspace.root / "config.yaml").write_text(
        yaml.safe_dump(cfg.model_dump(mode="json"))
    )
    with pytest.raises(StateError, match="target"):
        submit(Approvals(p, check), aid, lambda _: pytest.fail("wrong audience"))
    with p.session() as s:
        assert s.approvals.items[aid].status == "invalidated"


def test_recompile_revokes_approval_in_same_replayable_event(reviewed):
    p = reviewed
    aid = approve(p)
    compile_paper(p, Intent("human:test", "Refresh paper"))
    p.rebuild()
    with p.session() as s:
        assert s.approvals.items[aid].status == "invalidated"
        assert not s.outer.drafts["general"].approval_id
        assert all(i.status == "drafted" for i in s.issues.items.values())


def test_review_bound_and_approval_gates(ready_draft):
    p = ready_draft
    before = p.workspace.log.read_bytes()
    dry = cli(p, "--dry-run", "draft", "review", "general", "--start-version", "1")
    assert dry["dry_run"] and before == p.workspace.log.read_bytes()
    cli(p, "audit")
    ctrl = Approvals(p, check)
    with pytest.raises(StateError, match="draft review"):
        ctrl.create("general", "human:test", "no critic yet", 10)
    review = cli(
        p, "draft", "review", "general", "--start-version", "1", "--max-rounds", "1"
    )
    assert review["rounds"] == 1 and review["verdict"] == "revise"
    before = p.workspace.log.read_bytes()
    assert (
        cli(
            p, "draft", "review", "general", "--start-version", "1", "--max-rounds", "1"
        )
        == review
    )
    with pytest.raises(StateError, match="named human"):
        ctrl.create("general", "agent:critic", "not human", 10)
    ticket = ctrl.create("general", "human:test", "advisory reviewed", 10, dry_run=True)
    assert ticket.status == "ready" and before == p.workspace.log.read_bytes()


def test_editorial_handoff_is_not_a_started_workflow(reviewed):
    p = reviewed
    with p.session() as s:
        wf = s.research.workflow
        assert wf.handoffs and wf.status == "new"
    assert (
        "Start the workflow"
        in cli(p, "--dry-run", "workflow", "resume", code=3)["error"]["reason"]
    )
    assert (
        "Start the workflow" in cli(p, "workflow", "resume", code=3)["error"]["reason"]
    )
    result = cli(p, "workflow", "run", "--local", str(FIX / "reviews.json"), code=5)
    assert "task approve" in result["error"]["reason"]
    with p.session() as s:
        assert s.research.workflow.local_reviews == str(FIX / "reviews.json")
        assert wf.handoffs.items() <= s.research.workflow.handoffs.items()


def test_publication_honors_the_detected_lowercase_invitation_limit(ready_draft):
    p = ready_draft
    data = json.loads((FIX / "reviews.json").read_text())
    param = data["invitations"][0]["edit"]["note"]["content"]["rebuttal"]["value"][
        "param"
    ]
    param.pop("maxLength")
    param["maxlength"] = 10
    src = p.workspace.project_dir / "updated.json"
    src.write_text(json.dumps(data))
    fetch(p, LocalJsonReviewSource(src))
    assert p.validate_config().venue_suggestion.character_limit == 10
    assert cli(p, "draft", "review", "general", "--start-version", "1")["passed"]
    with pytest.raises(StateError, match="invitation's character limit"):
        Approvals(p, check).create("general", "human:test", "checked", 60)


def test_poll_discussion_deduplicates_and_reports_changes(ready_draft):
    p = ready_draft
    data = json.loads((FIX / "reviews.json").read_text())
    data["discussion"][0]["content"]["comment"]["value"] += " More detail."
    data["discussion"].append({"id": "comment2", "forum": "paper01", "content": {}})
    source = p.workspace.project_dir / "discussion.json"
    source.write_text(json.dumps(data))
    result = cli(p, "review", "poll", "--local", str(source))
    assert result["discussion_notifications"] == {
        "added": ["comment2"],
        "edited": ["comment1"],
        "deleted": [],
    }
    second = cli(p, "review", "poll", "--local", str(source))
    assert second["deduplicated"] and not any(
        second["discussion_notifications"].values()
    )


def test_manual_critic_text_only_reply_to_review(project):
    p = project
    cfg = p.validate_config().model_dump(mode="json")
    cfg["venue"].update(verified_by_human=True, character_limit=600)
    cfg["openreview"].update(
        forum_id="paper01",
        targets={
            "R1": {
                "invitation": "Example/2026/-/Rebuttal",
                "note_type": "Rebuttal",
                "content_field": "rebuttal",
                "signatures": ["Authors"],
                "readers": ["Venue"],
                "writers": ["Authors"],
            }
        },
    )
    (p.workspace.root / "config.yaml").write_text(yaml.safe_dump(cfg))
    raw = json.loads((FIX / "reviews.json").read_text())
    raw["reviews"] = raw["reviews"][:1]
    source = p.workspace.project_dir / "reviews.json"
    source.write_text(json.dumps(raw))
    snap = fetch(p, LocalJsonReviewSource(source))
    triage = yaml.safe_load((FIX / "triage.yaml").read_text())
    triage.update(issues=triage["issues"][:2], snapshot_id=snap["snapshot_id"])
    reviews = Reviews(p)
    issues = reviews.triage(TriageProposal.model_validate(triage), "worker", "triage")
    versions = {
        i.id: reviews.confirm(i.id, i.version, "human:test", "checked").version
        for i in issues
    }
    text = "The score is the number of correct examples. We did not measure latency."
    Responses(p).register(
        DraftInput(
            block_id="review1",
            target_reviewer="R1",
            text=text,
            issue_ids=list(versions),
            issue_versions=versions,
            no_evidence_reason="We did not measure latency.",
        ),
        0,
        "author",
        "draft",
    )
    cmd = ("draft", "review", "review1", "--start-version", "1")
    assert "Write the critic proposal" in cli(p, *cmd, code=5)["error"]["reason"]
    with p.session() as s:
        [d] = s.dispatches.items.values()
        c = json.loads(Path(d.context_bundle_path).read_text())
    Path(d.expected_output_path).write_text(
        json.dumps(
            {
                **c["context"]["binding"],
                "verdict": "accept",
                "coverage": "Both questions addressed",
                "tone_and_limits": "Neutral",
                "evidence": "Not measured",
                "feedback": "Ready for human review",
            }
        )
    )
    assert cli(p, *cmd)["passed"]
    t = Approvals(p, check).create("review1", "human:test", "checked", 60)
    assert t.pdf_hash is None and t.payload.note.replyto == "n1"
    assert (
        cli(p, "--dry-run", "submit", "--approval", t.approval_id)["payload"]
        == t.payload.model_dump()
    )
    with p.session() as s:
        versions = {k: v.version for k, v in s.issues.items.items()}
    Responses(p).register(
        DraftInput(
            block_id="review1",
            target_reviewer="R1",
            text=text + " Updated.",
            issue_ids=list(versions),
            issue_versions=versions,
            no_evidence_reason="We did not measure latency.",
        ),
        1,
        "author",
        "revise",
    )
    with p.session() as s:
        assert s.approvals.items[t.approval_id].status == "invalidated"
        assert all(i.status == "drafted" for i in s.issues.items.values())


def test_dry_run_rejects_bootstrapped_tampered_ticket_and_invalid_targets(reviewed):
    p = reviewed
    aid = approve(p)
    path = p.workspace.root / f"approvals/{aid}.json"
    pristine = path.read_bytes()
    path.write_text("{}")
    cli(p, "--dry-run", "submit", "--approval", aid, code=5)
    path.write_bytes(pristine)
    cfg_path = p.workspace.root / "config.yaml"
    cfg = yaml.safe_load(cfg_path.read_text())
    for fields, key, bad in [
        (cfg["openreview"], "forum_id", "other-paper"),
        (cfg["openreview"]["targets"]["general"], "invitation", "Wrong/-/Rebuttal"),
        (cfg["openreview"]["targets"]["general"], "content_field", "private_field"),
        (cfg["venue"], "character_limit", 1),
        (cfg["venue"], "verified_by_human", False),
    ]:
        old = fields[key]
        fields[key] = bad
        cfg_path.write_text(yaml.safe_dump(cfg))
        cli(p, "submit", "--dry-run", "--approval", aid, code=5)
        fields[key] = old
    cfg_path.write_text(yaml.safe_dump(cfg))
    assert cli(p, "submit", "--approval", aid)["dry_run"]
    cli(p, "submit", "--approval", aid, "--live", code=5)
    with p.session() as s:
        assert s.approvals.items[aid].status == "ready"
