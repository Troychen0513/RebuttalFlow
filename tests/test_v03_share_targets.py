import hashlib
import json

from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller.project import Project
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.ingestion.text import import_reviews


def test_shared_pack_only_includes_selected_current_replies_and_can_reimport_feedback(
    tmp_path,
):
    reviews = tmp_path / "reviews.md"
    reviews.write_text(
        "# R1\nCheck split A.\n# R2\nSecond reviewer text.\n", encoding="utf-8"
    )
    p = Project(tmp_path)
    p.init(review=import_reviews(reviews))
    t = WorkspaceTools(p)
    t.save_draft("common", "Shared budget.")
    t.save_draft("R1", "Earlier draft.")
    t.save_draft("R1", "Current matched results.")
    t.save_draft("R2", "Second reply text.")
    snapshot = p.workspace.root / "reviews/raw_snapshot.json"
    workspace = hashlib.sha256(snapshot.read_bytes()).hexdigest()
    snapshot.unlink()
    events = p.workspace.log.read_bytes()

    cli = CliRunner()
    args = ["--project-dir", str(tmp_path)]
    outcome = cli.invoke(
        app, [*args, "share", "--target", "R1", "--target", "R1", "--out", "one.html"]
    )
    assert outcome.exit_code == 0, outcome.output
    html = (tmp_path / "one.html").read_text(encoding="utf-8")
    assert html.count('data-target="R1"') == 1
    assert "Response v2" in html and "Current matched results." in html
    assert "Check split A." in html and f'data-workspace="{workspace}"' in html
    assert all(
        text not in html
        for text in [
            "Second reviewer text.",
            "Second reply text.",
            "Shared budget.",
            "Earlier draft.",
        ]
    )
    invalid = cli.invoke(app, [*args, "share", "--target", "R9", "--out", "bad.html"])
    assert invalid.exit_code == 2 and "Unknown share target" in invalid.stderr
    assert not (tmp_path / "bad.html").exists()
    assert p.workspace.log.read_bytes() == events and not snapshot.exists()

    comments = tmp_path / "from-advisor.json"
    comments.write_text(
        json.dumps(
            {
                "workspace": workspace,
                "comments": [
                    {
                        "comment_id": "C1",
                        "target": "R1",
                        "selected_text": "matched results",
                        "instruction": "Name the split.",
                        "created_at": "2026-01-01T00:00:00Z",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    result = cli.invoke(app, [*args, "feedback", "import", str(comments)])
    assert result.exit_code == 0, result.output
    assert p.rebuild().comments["C1"].target == "R1"
