import json
import threading
from contextlib import contextmanager
from http.client import HTTPConnection

import pytest

from rebuttalflow.cli.inspector import Inspector
from rebuttalflow.controller.project import Project
from rebuttalflow.models.workspace import WorkspaceConfig
from rebuttalflow.orchestrator.blind import run_blind
from rebuttalflow.orchestrator.native import WorkspaceTools


@contextmanager
def service(p, bridge=False):
    with Inspector(p, 0, bridge) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def call(path, body=None, origin=None):
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            headers = {
                "Content-Type": "application/json",
                "Origin": server.origin if origin is None else origin,
            }
            conn.request(
                "GET" if body is None else "POST",
                path,
                json.dumps(body) if body is not None else None,
                headers,
            )
            r = conn.getresponse()
            result = r.status, r.headers, r.read()
            conn.close()
            return result

        try:
            yield call
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize("replacement", ["Second", "{{metric:M1.unknown}}"])
def test_ui_and_optional_bridge(tmp_path, monkeypatch, replacement):
    p = Project(tmp_path)
    (tmp_path / "frozen.pdf").write_bytes(b"%PDF-1.4 content")
    p.init(
        WorkspaceConfig(
            project_name="Demo", frozen_pdf_path="frozen.pdf", default_agent="claude"
        )
    )
    t = WorkspaceTools(p)
    t.save_draft("common", "First edition.")
    payload = {"target": "common", "selected_text": "First", "instruction": "Revise"}

    def fake(role, instruction, context, schema, archive, timeout, *, fictional):
        assert not fictional and "selection" in context and "state" not in context
        return json.dumps({"replacement": replacement})

    monkeypatch.setattr("rebuttalflow.adapters.claude_json.request", fake)
    with service(p) as http:
        code, headers, body = http("/")
        assert (
            code == 200 and "default-src 'none'" in headers["Content-Security-Policy"]
        )
        assert b'aria-label="Reviews"' in body and b'aria-label="Feedback"' in body
        assert (
            json.loads(http("/api/workspace")[2])["html"]["common"]
            == "<p>First edition.</p>\n"
        )
        assert http("/api/workspace", origin="https://other.invalid")[0] == 403
        assert http("/api/frozen-pdf")[2] == b"%PDF-1.4 content"
        assert http("/api/frozen-pdf?path=private")[0] == 404
        assert (
            http("/api/suggest", payload)[0] == 403
            and http("/api/queue", payload)[0] == 200
        )
        assert (p.workspace.root / "feedback/queue.json").stat().st_size > 4
    with service(p, True) as http:
        code, _, res = http("/api/suggest", payload)
        assert code == 202
        key = json.loads(res)["job_id"]
        for _ in range(100):
            if json.loads(http("/api/job/" + key)[2])["status"] == "ready":
                break
        assert p.read().drafts["common"].rendered_text == "First edition."
        code, _, result = http("/api/accept", {"job_id": key})
        if replacement == "Second":
            assert code == 200
            assert p.read().drafts["common"].rendered_text == "Second edition."
        else:
            assert code == 400
            assert "unresolved metric binding" in json.loads(result)["error"]
            assert p.read().drafts["common"].rendered_text == "First edition."


@pytest.mark.parametrize("agent", ["codex", "claude"])
def test_redteam_mock_cli(project, agent, monkeypatch):
    WorkspaceTools(project).save_draft("common", "Submitted text")

    def fake(role, instruction, context, schema, archive, timeout, *, fictional):
        assert context["responses"] == {"common": "Submitted text"}
        assert list(archive.iterdir()) == [] and not fictional
        return '{"findings":[{"target":"common","severity":"dealbreaker","critique":"No baseline"}]}'

    monkeypatch.setattr(f"rebuttalflow.adapters.{agent}_json.request", fake)
    run_blind(project, "ac", agent)
    assert len(project.read().redteam) == 1
    assert "dealbreakers:common" in WorkspaceTools(project).rebuttal_brief()


def test_codex_blind_process_receives_no_host_history(project, tmp_path, monkeypatch):
    from rebuttalflow.adapters import codex_json
    from rebuttalflow.adapters.process import environment

    store = tmp_path / "host-codex"
    store.mkdir()
    (store / "auth.json").write_text("{}")
    (store / "history.jsonl").write_text("PRIVATE_HOST_HISTORY")
    monkeypatch.setenv("CODEX_HOME", str(store))
    monkeypatch.setenv("OPENREVIEW_TOKEN", "SECRET")
    monkeypatch.setattr(codex_json, "binary", lambda: tmp_path / "fake-codex")
    monkeypatch.setattr(codex_json, "require_sandbox", lambda: None)

    def launch(argv, cwd, archive, timeout, *, prefixes, extra, stdin_path):
        from pathlib import Path

        assert {p.name for p in Path(extra["CODEX_HOME"]).iterdir()} == {"auth.json"}
        assert "OPENREVIEW_TOKEN" not in environment(cwd, prefixes) | extra
        assert "--ignore-user-config" in argv and "--ephemeral" in argv
        assert "PRIVATE_HOST_HISTORY" not in stdin_path.read_text()
        (cwd / "answer.json").write_text('{"findings":[]}')
        (archive / "stdout.log").write_text('{"type":"turn.completed"}\n')
        return 0, "succeeded"

    monkeypatch.setattr(codex_json, "launch", launch)
    WorkspaceTools(project).save_draft("common", "Public draft.")
    assert run_blind(project, "ac", "codex")["redteam"] == []
