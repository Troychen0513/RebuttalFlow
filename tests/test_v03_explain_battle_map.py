import json

from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller.project import Project
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.ingestion.text import import_reviews


def test_map_explains_highest_priority_per_reviewer_and_shared_effort(tmp_path):
    reviews = tmp_path / "reviews.md"
    reviews.write_text(
        "# R1\nRating: 5\nConfidence: 4\nMore baselines? More runs?\n"
        "# R2\nRating: 2\nConfidence: 4\nIs there a control?",
        encoding="utf-8",
    )
    p = Project(tmp_path)
    p.init(review=import_reviews(reviews))
    t = WorkspaceTools(p)
    t.upsert_issues(
        [
            {
                "id": issue,
                "reviewer_id": owner,
                "original_quote": quote,
                "summary": quote,
                "action_type": "experiment",
                "overlap_group": "matched experiment",
                "priority": priority,
            }
            for issue, owner, priority, quote in [
                ("R1-W1", "R1", "must_win", "More baselines?"),
                ("R1-W2", "R1", "low", "More runs?"),
                ("R2-W1", "R2", "high", "Is there a control?"),
            ]
        ]
    )
    cli = CliRunner().invoke(app, ["--project-dir", str(tmp_path), "map", "--json"])
    assert cli.exit_code == 0, cli.output
    [group] = json.loads(cli.stdout)["experiments"]
    assert group["roi_score"] == 1.92
    assert group["score_inputs"] == {
        "effort_weight": 2.5,
        "reviewers": [
            {"reviewer_id": "R1", "leverage": 1.5, "priority_weight": 2.0},
            {"reviewer_id": "R2", "leverage": 1.2, "priority_weight": 1.5},
        ],
    }
    assert set(group["issues"]) == {"R1-W1", "R1-W2", "R2-W1"}
