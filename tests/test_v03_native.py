import io
import json

import pytest

from rebuttalflow.controller.project import Project
from rebuttalflow.mcp.server import TOOLS, serve
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.ingestion.text import import_reviews


@pytest.fixture
def native(tmp_path):
    path = tmp_path / "reviews.md"
    path.write_text(
        "".join(
            f"# R{i}\nRating: 5\nWhere is the ablation? Read Table 2.\n"
            for i in (1, 2, 3)
        )
    )
    p = Project(tmp_path)
    p.init(review=import_reviews(path))
    return WorkspaceTools(p)


def issues():
    return [
        {
            "id": f"R{i}-W1",
            "reviewer_id": f"R{i}",
            "original_quote": "Where is the ablation?",
            "summary": "Ablation",
            "action_type": "experiment",
            "overlap_group": "shared",
            "priority": "high",
        }
        for i in (1, 2, 3)
    ]


def test_roi_and_quote_immutability(native):
    items = issues()
    items.append(
        {
            "id": "R1-W2",
            "reviewer_id": "R1",
            "original_quote": "Read Table 2.",
            "summary": "Present",
            "action_type": "pdf_refute",
            "pdf_anchor": "p.3 Table 2",
        }
    )
    native.upsert_issues(items)
    battle = native.get_battle_map()
    assert battle["experiments"][0]["reviewers"] == ["R1", "R2", "R3"]
    assert battle["experiments"][0]["roi_score"] > 2 and battle["pdf_refute"][0][
        "pdf_anchors"
    ] == ["p.3 Table 2"]
    with pytest.raises(ValueError, match="quote"):
        native.upsert_issues([{**items[0], "original_quote": "Read Table 2."}])
    assert len(native.rebuttal_brief().encode()) <= 2600
    assert len(native.rebuttal_brief(format="json")) == 6


def test_stdio(native):
    messages = [
        {"id": 1, "method": "initialize"},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list"},
        {"id": 3, "method": "tools/call", "params": {"name": "rebuttal_brief"}},
        {"id": 4, "method": "tools/call", "params": {"name": "submit"}},
    ]
    out = io.StringIO()
    serve(
        native.project,
        stdin=io.StringIO(
            "".join(json.dumps({"jsonrpc": "2.0", **m}) + "\n" for m in messages)
        ),
        stdout=out,
    )
    replies = [json.loads(x) for x in out.getvalue().splitlines()]
    assert len(replies) == 4 and len(TOOLS) == 10
    assert [x["name"] for x in replies[1]["result"]["tools"]] == list(TOOLS)
    assert not replies[2]["result"]["isError"] and "error" in replies[3]


def test_partial_update_preserves_historical_quote_and_links(native):
    native.upsert_issues(issues())
    native.upsert_issues(
        [{"id": "R1-W1", "status": "ready", "stance_note": "Measured."}]
    )
    issue = native.get_context("issue", "R1-W1")
    assert (
        issue.status == "ready"
        and issue.original_quote == "Where is the ablation?"
        and issue.overlap_group == "shared"
    )
    with pytest.raises(ValueError):
        native.upsert_issues([{"id": "new", "status": "ready"}])


def test_cross_reviewer_numbers_and_coverage(native):
    native.upsert_issues(issues())
    native.save_draft("R1", "Accuracy is 91%.", ["R1-W1"])
    native.save_draft("R3", "Accuracy: 90%.", ["R3-W1"])
    codes = {f["code"] for f in native.check_preflight()["findings"]}
    assert {"uncovered", "inconsistent"} <= codes


def test_installed_stdio_pipe_and_command_surface(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    from typer.main import get_command
    from typer.testing import CliRunner

    from rebuttalflow.cli.main import app

    visible = {
        name for name, cmd in get_command(app).commands.items() if not cmd.hidden
    }
    assert visible == {
        "init",
        "setup",
        "review",
        "brief",
        "map",
        "metric",
        "recon",
        "check",
        "export",
        "ui",
        "share",
    }
    runner = CliRunner()
    assert runner.invoke(app, ["--project-dir", str(tmp_path), "init"]).exit_code == 0
    binary = Path(sys.executable).parent / "rebuttal"
    # A fresh Python process, real stdin/stdout, no providers or worker CLI.
    result = subprocess.run(
        [str(binary), "--project-dir", str(tmp_path), "mcp", "serve"],
        input=json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "rebuttal_brief", "arguments": {}},
            }
        )
        + "\n",
        text=True,
        capture_output=True,
        timeout=10,
        check=True,
    )
    assert not json.loads(result.stdout)["result"]["isError"] and not result.stderr


def test_free_prose_is_not_a_binding(native, tmp_path):
    from rebuttalflow.outer_loop.drafting.export import export_replies

    native.save_draft(
        "R1", "k = 5; this is 2x faster; seed = 7; accuracy is 78.4% on A."
    )
    native.save_draft(
        "R3", "k = 10; this is 5% higher; seed = 9; accuracy is 64.2% on B."
    )
    checks = native.check_preflight()
    assert checks["passed"]
    assert {(f["target"], f["severity"]) for f in checks["findings"]} == {
        ("R1", "warning"),
        ("R3", "warning"),
    }
    assert all("accuracy%" in f["message"] for f in checks["findings"])
    assert export_replies(native.project, tmp_path / "out", "openreview")["R1"] > 0


@pytest.mark.parametrize(
    "first, second, warn",
    [
        ("1e-3", "1E-4", True),
        ("1e2", "+100", False),
        ("1.e2", "100", False),
        ("-.75", "-7.5e-1", False),
        ("1.0e-2%", ".1%", True),
        ("1e-2%", ".01", False),
        ("1e", "2", False),
        ("1e99999999999999999999999", "2", False),
        ("10ms", "12ms", True),
    ],
)
def test_preflight_compares_complete_scientific_measurements(
    native, first, second, warn
):
    native.save_draft("R1", f"Loss = {first}.")
    native.save_draft("R2", f"Loss was {second}.")
    result = native.check_preflight()
    assert result["passed"]
    assert {(f["target"], f["code"], f["severity"]) for f in result["findings"]} == (
        {("R1", "inconsistent", "warning"), ("R2", "inconsistent", "warning")}
        if warn
        else set()
    )


def test_brief_budgets_and_chinese_stances(tmp_path):
    from rebuttalflow.models.workspace import WorkspaceConfig

    owners = [f"R{i}" for i in range(1, 6)]
    path = tmp_path / "reviews.md"
    path.write_text("".join(f"# {owner}\nAblation?\n" for owner in owners))
    p = Project(tmp_path)
    p.init(
        WorkspaceConfig(project_name="demo", char_limit=1000, common_char_limit=250),
        import_reviews(path),
    )
    tools = WorkspaceTools(p)
    tools.save_draft("common", "abc")
    stance = "目前仅能确认长上下文设置下的增益"
    tools.upsert_issues(
        [
            {
                "id": owner + "-W1",
                "reviewer_id": owner,
                "original_quote": "Ablation?",
                "summary": "Ablation",
                "action_type": "experiment",
                "stance_note": stance * 12,
            }
            for owner in owners
        ]
    )
    sections = tools.rebuttal_brief(format="json")
    for owner in owners:
        assert owner in sections["Reviewers"] and owner + "-W1" in sections["Open"]
        assert any(
            row.startswith(owner + " ") and stance in row
            for row in sections["Reviewers"].split("; ")
        )
    assert (
        "common" in sections["Reviewers"]
        and "3/250 (+247 left)" in sections["Reviewers"]
    )
    assert len(tools.rebuttal_brief().encode()) <= 2600


def test_metric_impact_lists_only_bound_drafts_without_reading_the_source(
    native, tmp_path
):
    from typer.testing import CliRunner

    from rebuttalflow.cli.main import app

    native.upsert_issues(issues())
    source = tmp_path / "result.json"
    source.write_text('{"gain": 3}')
    native.bind_metric("M1", source.name, ["R2-W1"])
    native.save_draft("R1", "{{metric:M1.gain}} and {{table:M1}}")
    native.save_draft("common", "{{table:M1}}")
    native.save_draft("R2", "Gain was 3.", ["R2-W1"])
    source.unlink()
    history = native.project.workspace.log.read_bytes()
    runner = CliRunner()
    args = ["--project-dir", str(tmp_path), "metric", "impact"]
    result = runner.invoke(app, [*args, "M1"])
    assert result.exit_code == 0
    assert json.loads(result.stdout) == {
        "metric_id": "M1",
        "source_path": source.name,
        "linked_issue_ids": ["R2-W1"],
        "bound_drafts": ["R1", "common"],
    }
    missing = runner.invoke(app, [*args, "M2"])
    assert missing.exit_code == 2 and "Unknown metric: M2" in missing.stderr
    assert native.project.workspace.log.read_bytes() == history
