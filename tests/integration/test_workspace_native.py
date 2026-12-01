import json
import subprocess
import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller.project import Project
from rebuttalflow.mcp.server import handle


def cli(root, *args, code=0):
    r = CliRunner().invoke(app, ["--project-dir", str(root), "--json", *args])
    assert r.exit_code == code, (r.output, r.exception)
    return json.loads(r.output)


def call(p, name, **args):
    result = handle(
        p,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": args},
        },
    )["result"]
    assert not result.get("isError"), result
    return json.loads(result["content"][0]["text"])


def test_local_review_to_clean_export(tmp_path):
    p = Project(tmp_path)
    (tmp_path / "reviews.md").write_text("# R1\nDoes it generalize?\n")
    snap = cli(tmp_path, "review", "import-text", str(tmp_path / "reviews.md"))
    issue = {
        "id": "Q1",
        "review_id": "R1",
        "source_note_id": "local-R1",
        "original_quote": "Does it generalize?",
        "summary": "Scope",
        "concern": "Scope",
        "type": "empirical",
        "route": "empirical",
        "response_strategy": "Test generality",
    }
    strategy = {
        "strategy_id": "S1",
        "strategy_type": "analysis",
        "issue_ids": ["Q1"],
        "rationale": "Compare domains",
        "expected_outcome": "Generalizes",
    }
    call(
        p,
        "propose_plan",
        snapshot_id=snap["snapshot_id"],
        issues=[issue],
        strategies=[strategy],
    )
    cli(
        tmp_path,
        "--dry-run",
        "plan",
        "confirm",
        "--all-proposed",
        "--actor",
        "human:a",
        "--reason",
        "reviewed",
    )
    cli(
        tmp_path,
        "plan",
        "confirm",
        "--all-proposed",
        "--actor",
        "human:a",
        "--reason",
        "reviewed",
    )
    (tmp_path / "claim.json").write_text(
        json.dumps(
            {
                "claim_id": "C001",
                "statement": "Generalizes",
                "claim_type": "empirical",
                "paper_location": "Intro",
                "confidence_status": "pending",
            }
        )
    )
    cli(
        tmp_path,
        "claim",
        "register",
        "--file",
        str(tmp_path / "claim.json"),
        "--expected-version",
        "0",
        "--actor",
        "agent:p",
        "--reason",
        "hypothesis",
    )
    (tmp_path / "data.json").write_text('{"generalizes":false}')
    e = call(
        p,
        "record_external_result",
        path="data.json",
        issue_ids=["Q1"],
        claim_impacts={"C001": "refutes"},
    )["evidence"]
    assert call(
        p, "evaluate_impact", entity_type="evidence", entity_id=e["evidence_id"]
    )["affected_reviewers"] == ["R1"]
    call(
        p,
        "propose_plan",
        strategies=[
            {
                **strategy,
                "strategy_id": "S2",
                "strategy_type": "limitation",
                "supersedes_strategy_id": "S1",
            }
        ],
    )
    call(
        p,
        "propose_adaptation",
        proposal={
            "reevaluation_id": "A",
            "strategy_id": "S1",
            "strategy_version": 2,
            "trigger_evidence_ids": [e["evidence_id"]],
            "claim_impacts": {"C001": "refutes"},
            "verdict": "needs_strategy_pivot",
            "proposed_strategy_id": "S2",
            "rationale": "Counterexample",
        },
    )
    cli(
        tmp_path,
        "adapt",
        "confirm",
        "A",
        "--expected-version",
        "1",
        "--actor",
        "human:a",
        "--reason",
        "Limit scope",
    )
    ver = call(p, "list_issues")[0]["version"]
    call(
        p,
        "propose_response_update",
        expected_version=0,
        draft={
            "block_id": "D",
            "target_reviewer": "R1",
            "issue_ids": ["Q1"],
            "issue_versions": {"Q1": ver},
            "strategy_ids": ["S2"],
            "evidence_ids": ["E001"],
            "no_evidence_reason": "We have no evidence for broader generality.",
            "text": "We have no evidence for broader generality. <!-- rf:reviewed -->",
        },
    )
    assert call(p, "run_audit")["passed"]
    summary = cli(tmp_path, "export")
    target = Path(summary["output"]) / "R1.md"
    assert target.read_text() == "We have no evidence for broader generality."
    assert summary["files"][0]["characters"] == len(target.read_text())


@pytest.mark.parametrize(
    "name", ["confirm_plan", "confirm_adaptation", "approval_create", "submit"]
)
def test_no_agent_gate(tmp_path, name):
    p = Project(tmp_path)
    p.init()
    before = p.workspace.log.read_bytes()
    reply = handle(
        p,
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": name, "arguments": {"actor": "human:a"}},
        },
    )
    assert "error" in reply or reply["result"]["isError"]
    assert p.workspace.log.read_bytes() == before


@pytest.mark.parametrize("client", ["codex", "claude", "cursor"])
def test_installed_stdio_without_thin_skill(tmp_path, client):
    plan = cli(tmp_path, "setup", client)
    config, skill = Path(plan["config"]), Path(plan["skill"])
    assert not config.exists() and not skill.exists()
    cli(tmp_path, "setup", client, "--write")
    cli(tmp_path, "setup", client, "--write")
    server = (
        tomllib.loads(config.read_text())["mcp_servers"]
        if client == "codex"
        else json.loads(config.read_text())["mcpServers"]
    )["rebuttalflow"]
    assert len(skill.read_text().splitlines()) < 100
    skill.unlink()
    cli(tmp_path, "init")
    requests = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-03-26"},
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "project_status", "arguments": {}},
        },
    ]
    proc = subprocess.run(
        [server["command"], *server["args"]],
        cwd=tmp_path,
        input="\n".join(map(json.dumps, requests)) + "\n",
        text=True,
        capture_output=True,
        check=True,
    )
    init, catalog, status = map(json.loads, proc.stdout.splitlines())
    assert init["result"]["protocolVersion"] == "2025-03-26"
    assert len(catalog["result"]["tools"]) == 12
    assert json.loads(status["result"]["content"][0]["text"]) == cli(tmp_path, "status")
    config.write_text("# unrelated" if client == "codex" else '{"other":true}')
    before = config.read_bytes()
    cli(tmp_path, "setup", client, "--write", code=2)
    assert config.read_bytes() == before
