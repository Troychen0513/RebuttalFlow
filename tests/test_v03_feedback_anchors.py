import json

from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller.project import Project
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.ingestion.text import import_reviews


def test_advisor_can_check_old_selections_and_record_a_disposition(tmp_path):
    reviews = tmp_path / "reviews.md"
    reviews.write_text("# R1\nExplain the gain.\n", encoding="utf-8")
    p = Project(tmp_path)
    p.init(review=import_reviews(reviews))
    t = WorkspaceTools(p)
    text = "The **gain** is stable.\n\nWe tested split A and repeated split A."
    t.save_draft("common", text)

    def comment(key, text, target="common"):
        return {
            "comment_id": key,
            "target": target,
            "selected_text": text,
            "instruction": "Check this passage.",
            "created_at": "2025-01-01T00:00:00Z",
        }

    t.manage_feedback(
        "import",
        {
            "comments": [
                comment("C1", "gain is\n stable"),
                comment("C2", "split A"),
                comment("C3", "prior value"),
                comment("C4", "Explain the gain.", "R1"),
                comment("C5", "gain"),
            ]
        },
    )
    t.manage_feedback("resolve", {"comment_id": "C5"})
    history = p.workspace.log.read_bytes()
    cli = CliRunner()
    args = ["--project-dir", str(tmp_path), "feedback"]
    assert set(json.loads(cli.invoke(app, [*args, "list"]).stdout)) == {
        "comments",
        "redteam",
    }
    report = cli.invoke(app, [*args, "list", "--check-anchors"])
    assert report.exit_code == 0, report.output
    assert json.loads(report.stdout)["anchors"] == {
        "C1": "present",
        "C2": "multiple_matches",
        "C3": "not_found",
        "C4": "draft_missing",
    }
    assert p.workspace.log.read_bytes() == history

    resolved = cli.invoke(app, [*args, "resolve", "C3", "--status", "dismissed"])
    assert resolved.exit_code == 0, resolved.output
    saved = p.rebuild()
    assert saved.comments["C3"].status == "dismissed"
    assert saved.drafts["common"].rendered_text == text
    assert (
        "C3"
        not in json.loads(cli.invoke(app, [*args, "list", "--check-anchors"]).stdout)[
            "anchors"
        ]
    )
