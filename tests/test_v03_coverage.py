import json

from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller.project import Project
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.ingestion.text import import_reviews


def test_coverage_view_and_preflight_share_the_nonempty_reply_links(tmp_path):
    reviews = tmp_path / "reviews.md"
    reviews.write_text("# R1\nBaseline? Seed?\n# R2\nNew dataset?\n", encoding="utf-8")
    p = Project(tmp_path)
    p.init(review=import_reviews(reviews))
    t = WorkspaceTools(p)
    t.upsert_issues(
        [
            {
                "id": "R1-W1",
                "reviewer_id": "R1",
                "original_quote": "Baseline?",
                "summary": "Matched baseline",
                "action_type": "pdf_refute",
                "priority": "high",
                "status": "ready",
            },
            {
                "id": "R1-W2",
                "reviewer_id": "R1",
                "original_quote": "Seed?",
                "summary": "Seed reporting",
                "action_type": "clarify",
            },
            {
                "id": "R2-W1",
                "reviewer_id": "R2",
                "original_quote": "New dataset?",
                "summary": "External validity",
                "action_type": "experiment",
                "status": "deferred",
                "stance_note": "Reserve the new dataset for a follow-up.",
            },
        ]
    )
    t.save_draft("R1", "See Table 2 for the matched baseline.", ["R1-W1", "R1-W1"])
    t.save_draft("common", " \n ", ["R1-W2"])
    check = t.check_preflight("R1")
    assert not check["passed"]
    assert [(f["code"], f["message"]) for f in check["findings"]] == [
        ("uncovered", "R1-W2")
    ]

    history = p.workspace.log.read_bytes()
    cli = CliRunner()
    args = ["--project-dir", str(tmp_path), "map", "--coverage"]
    result = cli.invoke(app, [*args, "--json"])
    assert result.exit_code == 0, result.output
    rows = json.loads(result.stdout)
    assert [r["id"] for r in rows] == ["R1-W1", "R1-W2", "R2-W1"]
    assert [(r["status"], r["reply_targets"]) for r in rows] == [
        ("ready", ["R1"]),
        ("open", []),
        ("deferred", []),
    ]
    assert rows[2]["stance_note"] == "Reserve the new dataset for a follow-up."
    text = cli.invoke(app, args).stdout
    assert (
        "R1-W2" in text and "no linked reply" in text and rows[2]["stance_note"] in text
    )
    assert history == p.workspace.log.read_bytes()

    t.save_draft("common", "We used five seeds.", ["R1-W2"])
    assert t.check_preflight("R1")["passed"]
    rows = json.loads(cli.invoke(app, [*args, "--json"]).stdout)
    assert rows[1]["reply_targets"] == ["common"]


def test_coverage_view_handles_a_workspace_before_triage(project):
    cli = CliRunner()
    args = ["--project-dir", str(project.workspace.project_dir), "map", "--coverage"]
    assert "No reviewer concerns recorded" in cli.invoke(app, args).stdout
    assert json.loads(cli.invoke(app, [*args, "--json"]).stdout) == []
