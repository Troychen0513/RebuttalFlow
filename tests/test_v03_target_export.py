import json

import pytest
from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller.project import Project
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.ingestion.text import import_reviews


@pytest.fixture
def selected_replies(tmp_path):
    path = tmp_path / "reviews.md"
    path.write_text("# R1\nWhy split A?\n# R2\nWhy split B?", encoding="utf-8")
    project = Project(tmp_path)
    project.init(review=import_reviews(path))
    t = WorkspaceTools(project)
    for r, split in [("R1", "A"), ("R2", "B")]:
        t.upsert_issues(
            [
                {
                    "id": r + "-W",
                    "reviewer_id": r,
                    "original_quote": f"Why split {split}?",
                    "summary": f"Scope for split {split}",
                    "action_type": "clarify",
                }
            ]
        )
    return t


def test_export_selects_saved_replies_and_ignores_other_drafts(
    selected_replies, tmp_path
):
    t = selected_replies
    t.save_draft("R1", "Split A uses matched settings.", ["R1-W"])
    t.save_draft("R2", "TODO")
    t.project.add_followup("R2", "Please clarify split B.")
    history = t.project.workspace.log.read_bytes()
    runner = CliRunner()
    args = ["--project-dir", str(tmp_path), "export"]
    assert runner.invoke(app, [*args, "--out", "all"]).exit_code == 2
    chosen = runner.invoke(app, [*args, "--target", "R1", "--out", "selected"])
    assert chosen.exit_code == 0, chosen.output
    assert json.loads(chosen.stdout) == {"R1": 30}
    assert {f.name for f in (tmp_path / "selected").iterdir()} == {
        "R1.md",
        "summary.json",
    }
    assert (tmp_path / "selected/R1.md").read_text() == "Split A uses matched settings."
    invalid = runner.invoke(app, [*args, "--target", "R9", "--out", "absent"])
    assert invalid.exit_code == 2 and "Unknown draft target" in invalid.stderr
    assert not (tmp_path / "absent").exists()
    assert history == t.project.workspace.log.read_bytes()


def test_export_requires_linked_common_reply_when_it_covers_the_selected_reviewer(
    selected_replies, tmp_path
):
    t = selected_replies
    t.save_draft("common", "Both comparisons use a fixed baseline.", ["R1-W"])
    t.save_draft("R1", "See the common response.")
    runner = CliRunner()
    args = ["--project-dir", str(tmp_path), "export"]
    partial = runner.invoke(app, [*args, "--target", "R1", "--out", "partial"])
    assert partial.exit_code == 2 and '"message": "R1-W"' in partial.stderr
    assert not (tmp_path / "partial").exists()
    complete = runner.invoke(
        app,
        [
            *args,
            "--target",
            "R1",
            "--target",
            "common",
            "--target",
            "R1",
            "--format",
            "one-page-tex",
            "--out",
            "pack",
        ],
    )
    assert complete.exit_code == 0, complete.output
    assert set(json.loads(complete.stdout)) == {"R1", "common"}
    tex = (tmp_path / "pack/rebuttal.tex").read_text()
    assert tex.count(r"\paragraph{R1}") == 1
    assert r"\paragraph{common}" in tex and r"\paragraph{R2}" not in tex
