import json

from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller.project import Project
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.ingestion.text import import_reviews


def test_draft_diff_uses_saved_rendered_revisions_including_metric_sync(tmp_path):
    review = tmp_path / "reviews.md"
    review.write_text(
        "# R1\nWhat is the gain?\n# R2\nWhat is the baseline?", encoding="utf-8"
    )
    p = Project(tmp_path)
    p.init(review=import_reviews(review))
    tools = WorkspaceTools(p)
    result = tmp_path / "results.json"
    result.write_text('{"gain": 90}', encoding="utf-8")
    tools.bind_metric("M1", result.name, [])
    tools.save_draft("R1", "Gain {{metric:M1.gain}}.\nStrength depends on the setting.")
    tools.save_draft("R2", "PRIVATE second reply.")
    result.write_text('{"gain": 91}', encoding="utf-8")
    tools.sync_metrics()
    tools.save_draft("R1", "Gain {{metric:M1.gain}}.\nMatched setting only.\n")
    # The event history remains authoritative even with no derived reply file.
    (p.workspace.root / "drafts/R1.rendered.md").unlink()
    result.unlink()

    history = p.workspace.log.read_bytes()
    runner = CliRunner()
    args = ["--project-dir", str(tmp_path), "state", "draft-diff", "R1"]
    latest = runner.invoke(app, args)
    assert latest.exit_code == 0, latest.output
    assert "-Strength depends on the setting." in latest.stdout
    assert "+Matched setting only." in latest.stdout
    assert "PRIVATE second reply." not in latest.stdout
    specific = runner.invoke(
        app, [*args, "--from-version", "1", "--to-version", "2", "--json"]
    )
    assert specific.exit_code == 0, specific.output
    data = json.loads(specific.stdout)
    assert data["from_version"] == 1 and data["to_version"] == 2
    assert data["from_char_count"] == data["to_char_count"]
    assert "-Gain 90." in data["diff"] and "+Gain 91." in data["diff"]
    invalid = runner.invoke(app, [*args, "--from-version", "42"])
    assert invalid.exit_code == 2 and "Unknown draft version" in invalid.stderr
    assert history == p.workspace.log.read_bytes()
    assert not (p.workspace.root / "drafts/R1.rendered.md").exists()


def test_first_saved_draft_can_be_compared_with_an_empty_version(project):
    tools = WorkspaceTools(project)
    tools.save_draft("common", "One line.")
    cli = CliRunner()
    args = ["--project-dir", str(project.workspace.project_dir), "state", "draft-diff"]
    first = cli.invoke(app, [*args, "common", "--json"])
    assert first.exit_code == 0, first.output
    info = json.loads(first.stdout)
    assert info["from_version"] == 0 and info["from_char_count"] == 0
    assert info["to_version"] == 1 and "+One line." in info["diff"]
    missing = cli.invoke(app, [*args, "R42"])
    assert missing.exit_code == 2 and "Unknown draft target" in missing.stderr


def test_draft_history_checks_the_full_log_before_showing_an_older_version(project):
    WorkspaceTools(project).save_draft("common", "One line.")
    with project.workspace.log.open("ab") as stream:
        stream.write(b'{"unfinished"')
    damaged = project.workspace.log.read_bytes()
    result = CliRunner().invoke(
        app,
        [
            "--project-dir",
            str(project.workspace.project_dir),
            "state",
            "draft-diff",
            "common",
            "--to-version",
            "1",
        ],
    )
    assert result.exit_code != 0
    assert "Incomplete event line" in result.stderr
    assert project.workspace.log.read_bytes() == damaged
