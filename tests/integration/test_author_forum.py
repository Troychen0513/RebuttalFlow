import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest
import yaml
from typer.testing import CliRunner

from rebuttalflow.adapters import author_review
from rebuttalflow.cli import review_cmd
from rebuttalflow.cli.main import app
from rebuttalflow.controller import approval_ctrl
from rebuttalflow.controller.approval_ctrl import Approvals
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.controller.workflow_ctrl import WorkflowControl
from rebuttalflow.models.review import ReviewData
from rebuttalflow.orchestrator import author_forum, proposals
from rebuttalflow.outer_loop.linters import check
from rebuttalflow.publisher.verifier import submit

URL = "https://openreview.net/forum?id=Paper123#discussion"
TARGET = "Conference/Submission123/Reviewer_dE"


def command(path, *options, url=URL, worker="codex"):
    return CliRunner().invoke(
        app,
        [
            "--project-dir",
            str(path),
            "--json",
            *options,
            "review",
            worker,
            url,
            "--actor",
            "human:operator",
        ],
    )


def snapshot():
    return ReviewData(
        forum={"id": "Paper123", "content": {"title": "PRIVATE_TITLE"}},
        reviews=[
            {
                "id": "private-note",
                "forum": "Paper123",
                "signatures": [TARGET],
                "content": {
                    "Summary": {"value": "The evaluation considers a single setting."},
                    "Questions": {"value": ["Could you compare paired seeds?"]},
                    "confidence": {"value": "PRIVATE_SCORE"},
                    "limitations": {"value": "PRIVATE_ACL", "readers": ["Area_Chairs"]},
                    "confidential_comments": {"value": "PRIVATE_CHAIR"},
                },
            }
        ],
        discussion=[
            {
                "id": "historical-response",
                "content": {"comment": {"value": "PRIVATE_HISTORY"}},
            }
        ],
        invitations=[
            {
                "id": "Venue/Submission123/-/Author_Response",
                "edit": {
                    "note": {
                        "replyto": "private-note",
                        "forum": "Paper123",
                        "content": {
                            "response": {"value": {"param": {"maxLength": 2000}}}
                        },
                    }
                },
            }
        ],
    )


@pytest.fixture
def service(tmp_path, monkeypatch):
    path = tmp_path / "private"
    roles, logins, gates = [], [], []

    def read(self, fid):
        logins.append(fid)
        assert fid == "Paper123"
        return snapshot()

    monkeypatch.setattr(review_cmd.AuthorReviewSource, "fetch", read)
    monkeypatch.setattr(review_cmd, "require_terminal", lambda: None)
    monkeypatch.setattr(
        review_cmd, "human_confirm", lambda question, data: gates.append(question)
    )
    monkeypatch.setattr(proposals, "preflight", lambda: None)

    def ask(role, instruction, data, schema, archive, timeout, *, fictional):
        assert fictional is False
        raw = json.dumps(data)
        assert all(
            word not in raw for word in ("PRIVATE_", TARGET, "private-note", "Paper123")
        )
        roles.append(role)
        if role == "triage":
            assert set(data["R1"]) == {"summary", "questions"}
            result = {
                "concerns": [
                    {
                        "reviewer": alias,
                        "quote": "Could you compare paired seeds?",
                        "summary": "Need a paired comparison",
                        "route": "empirical",
                        "response_strategy": "State the uncertainty.",
                        "experiment": {
                            "hypothesis": "Pairing reduces uncertainty",
                            "data_and_controls": "Hold the test split and compute fixed.",
                            "procedure": "Compare both policies on the same seeds.",
                            "metric_and_decision_rule": "Report a paired score difference and interval including zero.",
                        },
                    }
                    for alias in data
                ]
            }
        elif role == "author":
            result = {
                "text": next(iter(data["issues"]))
                + ": We propose using the same seeds. "
                + author_review.DISCLOSURE
                + (" We will report uncertainty." if "feedback" in data else "")
            }
        else:
            result = {
                "verdict": "revise" if roles.count(role) == 1 else "accept",
                "coverage": "Paired comparison covered.",
                "evidence": "No results claimed.",
                "tone_and_limits": "Anonymous.",
                "feedback": "State uncertainty.",
            }
        return json.dumps(result)

    monkeypatch.setattr(author_review, "request", ask)
    return path, roles, logins, gates


def route(path):
    config = path / ".rebuttal/config.yaml"
    cfg = yaml.safe_load(config.read_text())
    cfg["venue"].update(character_limit=2000, verified_by_human=True)
    cfg["openreview"]["targets"] = {
        TARGET: {
            "invitation": "Venue/Submission123/-/Author_Response",
            "note_type": "Author_Response",
            "content_field": "response",
            "signatures": ["Venue/Authors"],
            "writers": ["Venue/Authors"],
            "readers": ["Venue/Readers"],
        }
    }
    config.write_text(yaml.safe_dump(cfg))


def test_local_plan_and_terminal_boundary(tmp_path):
    path = tmp_path / "unwritten"
    r = command(path, "--dry-run")
    assert r.exit_code == 0 and json.loads(r.stdout)["network_accessed"] is False
    assert command(path).exit_code == 5
    assert (
        command(
            path, "--dry-run", url="https://elsewhere.invalid/forum?id=123"
        ).exit_code
        == 2
    )
    assert not path.exists()


def test_failed_audit_records_blocked_stage(service, monkeypatch):
    path, _, _, _ = service
    ask = author_review.request

    def with_identity(role, *args, **kwargs):
        result = json.loads(ask(role, *args, **kwargs))
        if role == "author":
            result["text"] += " We thank Example University."
        return json.dumps(result)

    monkeypatch.setattr(author_review, "request", with_identity)
    assert command(path).exit_code == 4
    with Project(path).session() as s:
        assert (s.research.workflow.stage, s.research.workflow.status) == (
            "audit",
            "blocked",
        )
        assert not s.approvals.items


@pytest.mark.parametrize("worker", ["codex", "claude"])
def test_private_forum_to_bound_dry_run_and_resume(service, monkeypatch, worker):
    path, roles, logins, gates = service
    if worker == "claude":
        monkeypatch.setattr(proposals, "claude_preflight", lambda: None)
        monkeypatch.setattr(author_review, "claude_request", author_review.request)
        monkeypatch.setattr(
            author_review, "request", lambda *a, **kw: pytest.fail("Codex invoked")
        )
    adapter = "claude_code" if worker == "claude" else "codex"
    r = command(path, worker=worker)
    assert r.exit_code == 5 and "openreview.targets" in r.output, (
        r.output,
        r.exception,
    )
    with Project(path).session() as s:
        assert (s.research.workflow.stage, s.research.workflow.status) == (
            "preview",
            "paused",
        )
        assert s.research.workflow.author_adapter == adapter
        assert {d.adapter for d in s.dispatches.items.values()} == {adapter}
    assert logins == ["Paper123"] and roles == [
        "triage",
        "author",
        "critic",
        "author",
        "critic",
    ]
    assert len(gates) == 2
    assert ("Claude Code" if worker == "claude" else "Codex") in gates[0]
    other = "codex" if worker == "claude" else "claude"
    blocked = command(path, worker=other)
    assert blocked.exit_code == 5 and "different agent" in blocked.output
    assert len(roles) == 5 and len(gates) == 2
    route(path)
    r = command(path, worker=worker)
    assert r.exit_code == 0, (r.output, r.exception)
    out = json.loads(r.stdout)
    [receipt] = out["submissions"]
    assert receipt["dry_run"] and receipt["pdf_hash"] is None
    assert out["experiments_run"] == out["posted"] == out["pdf_builds"] == 0
    note = receipt["payload"]["note"]
    assert note["forum"] == "Paper123" and note["replyto"] == "private-note"
    assert (
        note["content"]["response"]["value"] == out["preview"]["responses"][0]["text"]
    )
    assert "uncertainty" in note["content"]["response"]["value"]
    p = Project(path)
    with p.session() as s:
        assert s.approvals.items[receipt["approval"]].dry_run_only
        assert not (
            s.runs.items or s.tasks.items or s.research.builds or s.research.evidence
        )
        assert "paired score" in s.issues.items["R1-Q01"].response_strategy
    with pytest.raises(StateError, match="dry-run only"):
        submit(
            Approvals(p, check), receipt["approval"], lambda _: pytest.fail("live post")
        )
    assert (
        command(path, worker=worker).exit_code == 0
        and len(roles) == 5
        and len(gates) == 3
    )
    assert (
        command(path, url="OtherForum", worker=worker).exit_code == 5
        and len(logins) == 1
    )


def test_legacy_codex_workspace_cannot_resume_with_claude(service):
    path, roles, logins, gates = service
    path.mkdir()
    project = Project(path)
    project.init(forum_id="Paper123")
    ctrl = WorkflowControl(project, Intent("controller", "Legacy workflow"))
    ctrl.checkpoint(author_forum="Paper123", response_only=True)
    assert ctrl.view().research.workflow.author_adapter is None
    r = command(path, worker="claude")
    assert r.exit_code == 5 and "different agent" in r.output
    assert not roles and not logins and not gates


@pytest.mark.parametrize(
    ("worker", "label"), [("codex", "Codex"), ("claude", "Claude Code")]
)
def test_no_consent_no_external_call(service, monkeypatch, worker, label):
    path, roles, logins, _ = service

    def decline(question, data):
        assert f"external {label}" in question
        raise author_forum.pause("Declined")

    monkeypatch.setattr(review_cmd, "human_confirm", decline)
    assert command(path, worker=worker).exit_code == 5 and logins and not roles
    assert not list((path / ".rebuttal/dispatches").iterdir())


def test_failed_author_login_records_only_safe_progress_then_resumes(
    service, monkeypatch
):
    path, roles, _, _ = service
    with monkeypatch.context() as patch:

        def denied(*args):
            raise StateError(
                "author_login_http",
                "openreview",
                "OpenReview rejected login (HTTP 403)",
                "Private operator guidance",
                5,
            )

        patch.setattr(review_cmd.AuthorReviewSource, "fetch", denied)
        assert command(path).exit_code == 5 and not roles
    with Project(path).session() as s:
        wf = s.research.workflow
        assert wf.stage == "ingestion" and not wf.author_snapshot
        assert (
            wf.next_action == "author_login_http: OpenReview rejected login (HTTP 403)"
        )
    assert (
        command(path).exit_code == 5 and roles
    )  # Resumed; stopped only at the venue gate.


def test_expired_preview_asks_again_without_new_model_calls(service, monkeypatch):
    path, roles, _, gates = service
    assert command(path).exit_code == 5
    route(path)
    first = command(path)
    assert first.exit_code == 0, first.output
    old = json.loads(first.stdout)["submissions"][0]["approval"]

    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(UTC) + timedelta(hours=2)

    monkeypatch.setattr(approval_ctrl, "datetime", Later)
    next_run = command(path)
    assert next_run.exit_code == 0, next_run.output
    assert old != json.loads(next_run.stdout)["submissions"][0]["approval"]
    assert len(roles) == 5 and len(gates) == 4


def test_no_official_reviews_fails_closed(service, monkeypatch):
    path, roles, _, gates = service
    raw = snapshot()
    raw.reviews.clear()
    monkeypatch.setattr(review_cmd.AuthorReviewSource, "fetch", lambda *_: raw)
    assert command(path).exit_code == 5 and not roles and not gates


def test_literal_routes_complete_multiple_reviewers_in_one_command(
    service, monkeypatch
):
    path, roles, _, gates = service
    raw = snapshot()
    second = deepcopy(raw.reviews[0])
    second.update(id="private-note-2", signatures=[TARGET + "2"])
    raw.reviews.append(second)
    first = raw.invitations[0]
    sigs = ["Venue/Submission123/Authors"]
    first["edit"]["signatures"] = sigs
    first["edit"]["note"].update(
        signatures=sigs, readers=["Venue/Reviewers"], writers=sigs
    )
    second_inv = deepcopy(first)
    second_inv["id"] += "_2"
    second_inv["edit"]["note"]["replyto"] = second["id"]
    raw.invitations.append(second_inv)
    monkeypatch.setattr(review_cmd.AuthorReviewSource, "fetch", lambda *_: raw)
    r = command(path)
    assert r.exit_code == 0, (r.output, r.exception)
    out = json.loads(r.stdout)
    assert {x["payload"]["note"]["replyto"] for x in out["submissions"]} == {
        "private-note",
        "private-note-2",
    }
    assert len(gates) == 5 and roles.count("triage") == 1
    assert roles.count("critic") == roles.count("author") == 3


def test_public_comment_never_substitutes_for_author_reply(service, monkeypatch):
    path, _, _, gates = service
    raw = snapshot()
    inv = raw.invitations[0]
    inv["id"] = "Venue/Submission123/-/Public_Comment"
    sigs = ["Venue/Authors"]
    inv["edit"]["signatures"] = sigs
    inv["edit"]["note"].update(signatures=sigs, readers=["everyone"], writers=sigs)
    monkeypatch.setattr(review_cmd.AuthorReviewSource, "fetch", lambda *_: raw)
    assert command(path).exit_code == 5 and len(gates) == 2
    route(path)
    config = path / ".rebuttal/config.yaml"
    cfg = yaml.safe_load(config.read_text())
    cfg["openreview"]["targets"][TARGET].update(
        invitation=inv["id"], readers=["everyone"]
    )
    config.write_text(yaml.safe_dump(cfg))
    r = command(path)
    assert r.exit_code == 5 and "Public Comment" in r.output and len(gates) == 2
    with Project(path).session() as s:
        assert not s.approvals.items


@pytest.mark.parametrize(
    "failure",
    ["closed", "wrong_reply", "critic_rejects", "changed_snapshot", "declined_note"],
)
def test_no_approval_when_blocked(service, monkeypatch, failure):
    path, roles, _, _ = service
    raw = snapshot()
    if failure == "closed":
        raw.invitations[0]["expdate"] = 1
    if failure == "wrong_reply":
        raw.invitations[0]["edit"]["note"]["replyto"] = "some-other-review"
    if failure == "critic_rejects":
        ask = author_review.request

        def reject(role, *args, **kwargs):
            data = json.loads(ask(role, *args, **kwargs))
            if role == "critic":
                data["verdict"] = "revise"
            return json.dumps(data)

        monkeypatch.setattr(author_review, "request", reject)
    monkeypatch.setattr(review_cmd.AuthorReviewSource, "fetch", lambda *_: raw)
    assert command(path).exit_code == 5
    route(path)
    if failure == "changed_snapshot":
        raw.reviews[0]["content"]["Questions"]["value"] = ["Changed."]
        review_cmd.fetch(
            Project(path), review_cmd.AuthorReviewSource(), forum_id="Paper123"
        )
    if failure == "declined_note":

        def decline(question, contents):
            assert "LOCAL submission dry-run" in question
            raise author_forum.pause("Not approved")

        monkeypatch.setattr(review_cmd, "human_confirm", decline)
    r = command(path)
    assert r.exit_code == 5 and len(roles) == 5, r.output
    with Project(path).session() as state:
        assert not state.approvals.items
