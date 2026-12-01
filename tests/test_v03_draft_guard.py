import json

from rebuttalflow.mcp.server import handle


def call(project, name, **arguments):
    reply = handle(
        project,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
    )
    result = reply["result"]
    return result["isError"], json.loads(result["content"][0]["text"])


def test_mcp_save_can_require_the_draft_version_after_metric_refresh(project, tmp_path):
    source = tmp_path / "matches.json"
    source.write_text('{"gain": 10}', encoding="utf-8")
    assert not call(
        project,
        "bind_metric",
        metric_id="M1",
        source_path=source.name,
        issue_ids=[],
    )[0]
    original = "The gain is {{metric:M1.gain}}."
    assert not call(project, "save_draft", target="common", template_text=original)[0]
    error, first = call(project, "get_context", kind="draft", id="common")
    assert not error and first["version"] == 1

    source.write_text('{"gain": 11}', encoding="utf-8")
    assert not call(project, "sync_metrics")[0]
    log = project.workspace.log.read_bytes()
    error, rejected = call(
        project,
        "save_draft",
        target="common",
        template_text="The gain is still 10.",
        expected_version=first["version"],
    )
    assert error and rejected == {
        "message": "Draft changed; request a fresh suggestion"
    }
    assert project.workspace.log.read_bytes() == log

    error, current = call(project, "get_context", kind="draft", id="common")
    assert not error
    assert current["version"] == 2 and current["rendered_text"] == "The gain is 11."
    error, saved = call(
        project,
        "save_draft",
        target="common",
        template_text="The matched gain is {{metric:M1.gain}}.",
        expected_version=current["version"],
    )
    assert not error and saved["draft"]["version"] == 3
    assert saved["draft"]["rendered_text"] == "The matched gain is 11."
    assert saved["lint"]["passed"]


def test_save_schema_advertises_an_optional_expected_version(project):
    reply = handle(project, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tools = reply["result"]["tools"]
    schema = next(t["inputSchema"] for t in tools if t["name"] == "save_draft")
    assert len(tools) == 10
    assert "expected_version" in schema["properties"]
    assert "expected_version" not in schema["required"]
