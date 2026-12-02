import json

from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.orchestrator.native import WorkspaceTools


def test_author_can_record_and_replay_a_reference_comparison(project):
    cli = CliRunner()
    command = ["--project-dir", str(project.workspace.project_dir), "recon"]
    result = cli.invoke(app, [*command, "add", "Synthetic Retrieval Baseline"])
    assert result.exit_code == 0
    ref_id = json.loads(result.stdout)[0]["ref_id"]
    t = WorkspaceTools(project)
    assert ref_id in t.rebuttal_brief(format="json")["Recon"]
    comparison = "Our experiment matches the inference budget. The cited work uses a larger budget."
    result = cli.invoke(app, [*command, "note", ref_id, comparison])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["differentiation_note"] == comparison
    assert ref_id not in t.rebuttal_brief(format="json")["Recon"]
    history = project.workspace.log.read_bytes()
    assert cli.invoke(app, [*command, "note", ref_id, comparison]).exit_code == 0
    assert cli.invoke(app, [*command, "run", "--offline"]).exit_code == 0
    assert cli.invoke(app, [*command, "note", "REF-MISSING", comparison]).exit_code == 2
    assert cli.invoke(app, [*command, "note", ref_id, " \n "]).exit_code == 2
    assert project.workspace.log.read_bytes() == history
    note = project.workspace.root / "refs" / f"{ref_id}.md"
    note.unlink()
    assert project.rebuild().refs[ref_id].differentiation_note == comparison
    assert comparison in note.read_text(encoding="utf-8")
