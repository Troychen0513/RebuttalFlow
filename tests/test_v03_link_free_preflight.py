import json

import pytest
from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller.project import Project
from rebuttalflow.models.workspace import WorkspaceConfig
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.ingestion.text import import_reviews


@pytest.mark.parametrize(
    "reply",
    [
        "See https://doi.org/10.0000/example.",
        "See [the study](https://example.org/work).",
        "See [the study][p].\n\n[p]: https://example.org/work",
        "See [the study](//example.org/work).",
        "Review the public artifact at www.example.org/work.",
    ],
)
def test_link_free_preflight_is_opt_in_and_checks_external_references(project, reply):
    t = WorkspaceTools(project)
    t.save_draft("common", reply)
    assert t.check_preflight()["passed"]
    report = t.check_preflight(no_external_links=True)
    assert not report["passed"]
    assert [(f["code"], f["target"]) for f in report["findings"]] == [
        ("external_link", "common")
    ]


def test_cli_link_free_preflight_can_focus_on_one_reply_even_without_anonymity(
    tmp_path,
):
    reviews = tmp_path / "reviews.md"
    reviews.write_text("# R1\nWhy baseline?\n# R2\nHow tuned?", encoding="utf-8")
    p = Project(tmp_path)
    p.init(
        WorkspaceConfig(project_name="Example", anonymous=False),
        import_reviews(reviews),
    )
    t = WorkspaceTools(p)
    t.save_draft("R1", "We report the baseline in Table 2.")
    t.save_draft("R2", "See <mailto:author@example.org>.")
    cli = CliRunner()
    command = ["--project-dir", str(tmp_path), "check", "--json", "--no-external-links"]
    assert cli.invoke(app, [*command, "--target", "R1"]).exit_code == 0
    result = cli.invoke(app, command)
    assert result.exit_code == 1, result.output
    assert [
        (f["target"], f["code"]) for f in json.loads(result.stdout)["findings"]
    ] == [("R2", "external_link")]
