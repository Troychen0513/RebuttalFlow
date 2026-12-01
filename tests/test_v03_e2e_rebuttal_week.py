"""Seven days in a temporary workspace. No credentials, HTTP providers or agent binaries."""

import json

from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller.project import Project
from rebuttalflow.models.response import LockedSpan
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.recon import store


def test_frozen_rebuttal_week(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    runner = CliRunner()

    def cli(*args):
        result = runner.invoke(app, ["--project-dir", str(root), *args])
        assert result.exit_code == 0, (result.output, result.exception)
        return result.output

    (root / "paper.pdf").write_bytes(b"%PDF-1.4 frozen submission")
    (root / "reviews.md").write_text(
        '# R1\nCompare "New Paper".\n# R3\nWhat about gain?'
    )
    cli("init", "reviews.md", "--pdf", "paper.pdf", "--venue", "iclr")
    p = Project(root)
    t = WorkspaceTools(p)
    monkeypatch.setattr(
        store,
        "http",
        lambda url, timeout: (
            b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>https://arxiv.org/abs/2501.00001</id><title>New Paper</title><summary>Code: https://github.com/demo/example</summary></entry></feed>'
            if "export.arxiv" in url
            else b'{"stargazers_count":10}'
        ),
    )
    assert t.recon_references()[0].has_public_code
    t.upsert_issues(
        [
            {
                "id": r + "-W",
                "reviewer_id": r,
                "original_quote": quote,
                "summary": "Shared baseline",
                "action_type": "experiment",
                "overlap_group": "G1",
            }
            for r, quote in [("R1", 'Compare "New Paper".'), ("R3", "What about gain?")]
        ]
    )
    assert len(t.get_battle_map()["experiments"]) == 1
    csv = root / "experiment.csv"
    csv.write_text("model,gain\nours,2\n")
    cli("metric", "bind", "M1", "experiment.csv", "--issue", "R1-W", "--issue", "R3-W")
    template = "Gain: {{metric:M1.ours_gain}}. Measured on split A.\n\n{{table:M1}}"
    for k in ("common", "R1", "R3"):
        t.save_draft(
            k,
            template,
            [k + "-W"] if k != "common" else [],
            [LockedSpan(id="split", text="split A")],
        )
    t = WorkspaceTools(Project(root))
    assert "M1" in t.rebuttal_brief()
    csv.write_text("model,gain\nours,-1\n")
    assert set(t.sync_metrics()["updated_drafts"]) == {"common", "R1", "R3"}
    assert not t.check_preflight()["passed"]
    cli("share", "--out", str(root / "pack.html"))
    comments = {
        "comments": [
            {
                "comment_id": "A1",
                "author": "Advisor",
                "target": "R1",
                "selected_text": "split A",
                "instruction": "Note the reversal",
                "created_at": "2025-01-01T00:00:00Z",
            }
        ]
    }
    (root / "notes.json").write_text(json.dumps(comments))
    cli("feedback", "import", str(root / "notes.json"))
    assert "Note the reversal" in t.rebuttal_brief()
    cli("redteam", "prepare", "--persona", "R3", "--out", str(root / "blind.json"))
    blind = (root / "blind.json").read_text()
    assert (
        "Note the reversal" not in blind
        and "Compare" not in blind
        and "Gain: -1" in blind
    )
    for k in ("common", "R1", "R3"):
        text = template.replace("Measured on", "Negative result on")
        assert t.check_preflight(k, text)["passed"]
        t.save_draft(k, text)
    cli("feedback", "resolve", "A1")
    assert json.loads(cli("check", "--json"))["passed"]
    cli("export")
    assert "Gain: -1" in (root / "rebuttal-export/R3.md").read_text()
    assert (root / "paper.pdf").read_bytes() == b"%PDF-1.4 frozen submission"
