import json
from datetime import datetime

import pytest
from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller import brief
from rebuttalflow.controller.project import Project


def test_init_sets_independent_response_budgets_and_an_offset_deadline(
    tmp_path, monkeypatch
):
    runner = CliRunner()
    args = ["--project-dir", str(tmp_path)]
    result = runner.invoke(
        app,
        [
            *args,
            "init",
            "--venue",
            "acl",
            "--char-limit",
            "5000",
            "--common-char-limit",
            "3400",
            "--deadline",
            "2026-12-12T23:59:00-08:00",
        ],
    )
    assert result.exit_code == 0, result.output
    cfg = Project(tmp_path).config()
    assert (cfg.char_limit, cfg.common_char_limit) == (5000, 3400)
    assert cfg.deadline == datetime.fromisoformat("2026-12-13T07:59:00Z")

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat("2026-12-13T07:14:00Z").astimezone(tz)

    monkeypatch.setattr(brief, "datetime", Clock)
    data = json.loads(runner.invoke(app, [*args, "brief", "--json"]).stdout)
    assert "45m left" in data["Project"]
    assert "common 0/3400" in data["Reviewers"]


@pytest.mark.parametrize(
    "input_time, now, expected",
    [
        ("2026-12-13T08:00:00", "2026-12-13T07:59:01Z", "<1m left"),
        ("2026-12-13T08:00:00", "2026-12-13T08:00:00Z", "due now"),
        ("2026-12-13T08:00:00", "2026-12-13T08:45:00Z", "45m overdue"),
        ("2026-12-15T10:00:00", "2026-12-13T08:00:00Z", "2d 2h left"),
    ],
)
def test_brief_describes_the_deadline_with_legacy_utc_defaults(
    tmp_path, monkeypatch, input_time, now, expected
):
    from rebuttalflow.models.workspace import WorkspaceConfig

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat(now).astimezone(tz)

    monkeypatch.setattr(brief, "datetime", Clock)
    p = Project(tmp_path)
    p.init(
        WorkspaceConfig(
            project_name="Demo", deadline=datetime.fromisoformat(input_time)
        )
    )
    assert f"({expected})" in brief.brief(p, None, "json")["Project"]


@pytest.mark.parametrize(
    "options",
    [
        ["--deadline", "2026-12-12T23:59:00"],
        ["--deadline", "2026-12-12"],
        ["--deadline", "expired"],
        ["--char-limit", "0"],
        ["--common-char-limit", "-1"],
    ],
)
def test_init_rejects_invalid_constraints_without_creating_a_workspace(
    tmp_path, options
):
    result = CliRunner().invoke(app, ["--project-dir", str(tmp_path), "init", *options])
    assert result.exit_code == 2
    if options[0] == "--deadline":
        assert "time zone" in result.stderr
    assert not Project(tmp_path).workspace.root.exists()
