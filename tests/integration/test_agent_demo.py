import hashlib
import json
import sys
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from rebuttalflow.adapters import rehearsal
from rebuttalflow.cli.main import app
from rebuttalflow.controller.approval_ctrl import Approvals
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.orchestrator import agent_demo, proposals
from rebuttalflow.outer_loop.linters import check
from rebuttalflow.publisher.verifier import submit


@pytest.mark.parametrize("worker", ["codex", "claude"])
def test_preview_does_not_start_workers_or_create_project(tmp_path, worker):
    path = tmp_path / "not created"
    r = CliRunner().invoke(
        app, ["--project-dir", str(path), "--json", "--dry-run", "demo", worker]
    )
    assert r.exit_code == 0, r.output
    assert json.loads(r.stdout)["submit"] == "dry-run only"
    assert not path.exists()


def test_only_original_questions_are_packaged():
    old = yaml.safe_load(
        (
            Path(__file__).resolve().parents[2] / "examples/rebuttal_demo/reviews.yaml"
        ).read_text()
    )
    assert agent_demo.comments() == {
        r: [q["quote"] for q in qs] for r, qs in old.items()
    }


def test_refuses_existing_project_and_live_flag(tmp_path):
    (tmp_path / "keep.txt").write_text("original")
    runner = CliRunner()
    for extra in ([], ["--live"]):
        r = runner.invoke(
            app, ["--project-dir", str(tmp_path), "--json", "demo", "codex", *extra]
        )
        assert r.exit_code == 2 and "error" in json.loads(r.stderr)
    assert [p.name for p in tmp_path.iterdir()] == ["keep.txt"]


@pytest.mark.parametrize(
    ("worker", "probe", "adapter"),
    [("codex", "preflight", "codex"), ("claude", "claude_preflight", "claude_code")],
)
def test_unavailable_worker_fails_without_creating_a_project(
    tmp_path, monkeypatch, worker, probe, adapter
):
    def unavailable():
        raise ValueError("Cannot activate the sandbox")

    monkeypatch.setattr(proposals, probe, unavailable)
    path = tmp_path / "not created"
    outcome = CliRunner().invoke(
        app, ["--project-dir", str(path), "--json", "demo", worker]
    )
    assert outcome.exit_code == 2
    assert json.loads(outcome.stderr)["error"]["code"] == f"{adapter}_unavailable"
    assert not path.exists()


@pytest.fixture
def fake_codex(monkeypatch):
    monkeypatch.setattr(proposals, "preflight", lambda: None)
    calls = []

    def ask(role, instruction, data, schema, archive, timeout):
        calls.append(role)
        if role == "triage":
            assert len(data) == 23 and all(isinstance(s, str) for s in data.values())
            answer = {
                "plans": [
                    {
                        "key": "calibration",
                        "hypothesis": "Paired arms may agree.",
                        "design": "Return the parity of the seed on identical draws; complement the score for the other arm.",
                        "arms": ["regular", "inverse"],
                        "conditions": ["paired"],
                        "metrics": ["parity"],
                        "seeds": [1, 2, 3],
                    }
                ],
                "issues": [
                    {
                        "id": k,
                        "summary": v,
                        "route": "empirical" if k.endswith("01") else "clarification",
                        "plan": "calibration" if k.endswith("01") else None,
                    }
                    for k, v in data.items()
                ],
            }
        elif role == "coding":
            assert data["protocol"]["seeds"] == [1, 2, 3]
            answer = {
                "source": "def measure(seed):\n    return [dict(baseline=a,variable='paired',metrics={'parity':float((seed+i)%2)}) for i,a in enumerate(('regular','inverse'))]"
            }
        elif role == "author":
            assert data["measurements"]["E001"]["summary"][0]["n"] == 3
            answer = {
                "text": "\n".join(data["questions"])
                + " Synthetic comparison [E001, C001]."
                + (
                    " This does not establish real-world performance."
                    if "critique" in data
                    else ""
                )
            }
        else:
            assert role == "critic" and "candidate" in data and "critique" not in data
            answer = {
                "verdict": "revise"
                if "R1-Q01" in data["candidate"]
                and "real-world" not in data["candidate"]
                else "accept",
                "feedback": "State the limitations.",
                "tone_and_limits": "Neutral.",
                "coverage": "Complete.",
                "evidence": "Checked synthetic means.",
            }
        raw = json.dumps(answer)
        (archive / "answer.json").write_text(raw)
        return raw

    monkeypatch.setattr(rehearsal, "request", ask)
    return calls


@pytest.mark.skipif(
    sys.platform != "darwin", reason="Actual generated-code sandbox requires macOS"
)
@pytest.mark.parametrize("worker", ["codex", "claude"])
def test_standard_cli_mock_model_real_experiments(
    tmp_path, fake_codex, monkeypatch, worker
):
    if worker == "claude":
        monkeypatch.setattr(proposals, "claude_preflight", lambda: None)
        monkeypatch.setattr(rehearsal, "claude_request", rehearsal.request)
        monkeypatch.setattr(
            rehearsal, "request", lambda *a: pytest.fail("Codex invoked")
        )
    root = tmp_path / "new project"
    result = CliRunner().invoke(
        app, ["--project-dir", str(root), "--json", "demo", worker]
    )
    assert result.exit_code == 0, (result.output, result.exception)
    report = json.loads(result.stdout)
    assert (
        report["issues"],
        report["runs"],
        report["critiques"],
        report["dry_runs"],
        report["posted"],
        report["pdf_builds"],
    ) == (23, 1, 4, 3, 0, 0)
    assert fake_codex.count("triage") == fake_codex.count("coding") == 1
    assert fake_codex.count("critic") == fake_codex.count("author") == 4
    out = root / "deliverables"
    assert (out / "R1-v1.md").read_bytes() != (out / "R1-final.md").read_bytes()
    ctrl = Approvals(Project(root), check)
    with ctrl.project.session(dry_run=True) as s:
        adapter = "claude_code" if worker == "claude" else "codex"
        assert {d.adapter for d in s.dispatches.items.values()} == {adapter}
    before = (root / ".rebuttal/state/events.jsonl").read_bytes()
    for r in ("R1", "R2", "R3"):
        receipt = json.loads((out / f"{r}-dry-run.json").read_bytes())
        assert receipt == submit(ctrl, receipt["approval"])
        with ctrl.project.session(dry_run=True) as s:
            assert s.approvals.items[receipt["approval"]].dry_run_only
        assert (
            receipt["content_hash"]
            == "sha256:"
            + hashlib.sha256((out / f"{r}-final.md").read_bytes()).hexdigest()
        )
        assert (
            receipt["pdf_hash"] is None
            and receipt["payload"]["note"]["replyto"] == "fixture-" + r
        )
        with pytest.raises(StateError, match="dry-run only"):
            submit(
                ctrl, receipt["approval"], lambda _: pytest.fail("transport invoked")
            )
    assert before == (root / ".rebuttal/state/events.jsonl").read_bytes()


def test_rejected_plan_is_archived_without_running_or_approving(tmp_path, monkeypatch):
    monkeypatch.setattr(proposals, "preflight", lambda: None)
    calls = []

    def malformed(*args):
        calls.append(args[0])
        return '{"plans":[],"issues":[]}'

    monkeypatch.setattr(rehearsal, "request", malformed)
    root = tmp_path / "failed"
    res = CliRunner().invoke(
        app, ["--project-dir", str(root), "--json", "demo", "codex"]
    )
    assert res.exit_code != 0 and calls == ["triage"]
    assert list((root / ".rebuttal/dispatches").glob("*/diagnostic.txt"))
    with Project(root).session() as state:
        assert not state.runs.items and not state.approvals.items


@pytest.mark.skipif(
    sys.platform != "darwin", reason="Actual generated-code sandbox requires macOS"
)
@pytest.mark.parametrize("failure", ["invalid_evidence", "critic_rejects"])
def test_no_fixture_approval_on_failure(tmp_path, fake_codex, monkeypatch, failure):
    fake = rehearsal.request

    def request(role, *args):
        data = json.loads(fake(role, *args))
        if role == "coding" and failure == "invalid_evidence":
            data["source"] = "def measure(seed): return []"
        if role == "critic":
            data["verdict"] = "revise"
        return json.dumps(data)

    monkeypatch.setattr(rehearsal, "request", request)
    root = tmp_path / failure
    r = CliRunner().invoke(app, ["--project-dir", str(root), "--json", "demo", "codex"])
    assert r.exit_code == 4, r.output
    with Project(root).session() as s:
        assert not s.approvals.items and len(s.runs.items) == 1
        assert len(s.outer.critiques) == (0 if failure == "invalid_evidence" else 2)
    assert not list((root / "deliverables").glob("*-dry-run.json"))
