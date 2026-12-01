"""HTTP contract tests: real controller and event log, mock reader and model roles."""

import http.client
import json
import os
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
import server
from workflow import Reader

from rebuttalflow.adapters import author_review
from rebuttalflow.cli.inspector import Inspector
from rebuttalflow.controller.project import Project
from rebuttalflow.orchestrator import proposals

# Reuse the core's design-only role responses and fictional author-visible snapshot.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests/integration"))
from test_author_forum import service, snapshot  # noqa: F401

MAIL, PASS, TOKEN = (
    "local-studio@example.invalid",
    "pw-memory-marker",
    "temporary-token-marker",
)


def test_persistent_inspector_gates_and_origin(tmp_path):
    from rebuttalflow.models.issue import TriageItem
    from rebuttalflow.orchestrator.native import WorkspaceTools
    from rebuttalflow.outer_loop.ingestion import fetch
    from rebuttalflow.outer_loop.ingestion.text import TextReviews

    p = Project(tmp_path)
    p.init()
    source = tmp_path / "reviews.md"
    source.write_text("Where is the control?")
    snap = fetch(p, TextReviews(source))
    WorkspaceTools(p).propose_plan(
        snapshot_id=snap["snapshot_id"],
        issues=[
            TriageItem.model_validate(
                {
                    "id": "Q",
                    "review_id": "R1",
                    "source_note_id": "local-R1",
                    "original_quote": "control",
                    "summary": "Control",
                    "concern": "Control",
                    "route": "clarification",
                    "type": "clarification",
                    "response_strategy": "Clarify",
                }
            )
        ],
    )
    with Inspector(p, 0) as srv:
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()

        def api(path, body=None, origin=None):
            conn = http.client.HTTPConnection(*srv.server_address, timeout=5)
            conn.request(
                "GET" if body is None else "POST",
                path,
                None if body is None else json.dumps(body),
                {"Origin": origin or srv.origin, "Content-Type": "application/json"},
            )
            res = conn.getresponse()
            data = json.loads(res.read())
            assert res.getheader("Content-Security-Policy")
            conn.close()
            return res.status, data

        try:
            pins = api("/api/workspace")[1]["proposed"]
            body = {"plan": pins, "actor": "human:test", "reason": "Reviewed"}
            assert api("/api/confirm-plan", body, "https://elsewhere.invalid")[0] == 403
            assert api("/api/confirm-plan", {**body, "actor": "agent:p"})[0] == 403
            assert api("/api/confirm-plan", body)[0] == 200
            assert api("/api/confirm-plan", body)[0] == 409
            assert api("/api/submit", {})[0] == 404
            assert api("/api/export", {"output": "/tmp"})[0] == 400
            assert api("/.rebuttal/config.yaml")[0] == 404
        finally:
            srv.shutdown()
            thread.join()
    with Project(tmp_path).session() as s:
        assert s.get_issue("Q").human_confirmed


URL = "https://openreview.net/forum?id=Paper123"


class Reply:
    status_code = 200

    def __init__(self, value):
        self.value = value

    def json(self):
        return self.value

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def raise_for_status(self):
        pass


@pytest.fixture
def reader(monkeypatch):
    raw = snapshot()
    raw.reviews[0]["invitations"] = ["Venue/-/Official_Review"]
    sigs = ["Venue/Submission123/Authors"]
    edit = raw.invitations[0]["edit"]
    edit["signatures"] = sigs
    edit["note"].update(signatures=sigs, readers=["Venue/Reviewers"], writers=sigs)

    class Transport:
        def __init__(self):
            self.headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def post(self, url, **kw):
            assert url == "https://api2.openreview.net/login"
            assert not self.trust_env and not kw["allow_redirects"]
            assert kw["json"]["password"] == PASS and kw["json"]["id"] == MAIL
            return Reply({"token": TOKEN})

        def get(self, url, params, **kw):
            assert (
                self.headers["Authorization"] == "Bearer " + TOKEN
                and not kw["allow_redirects"]
            )
            k = url.rsplit("/", 1)[1]
            records = (
                []
                if "after" in params
                else raw.invitations
                if k == "invitations"
                else [raw.forum]
                if "id" in params
                else raw.reviews + raw.discussion
            )
            return Reply({k: records})

    monkeypatch.setattr(
        Reader, "_client", lambda self: SimpleNamespace(session=Transport())
    )
    return raw


@pytest.fixture
def bridge(tmp_path, monkeypatch, request):
    # Production has no configurable listen address. Use an ephemeral port only in tests.
    monkeypatch.setattr(server, "PORT", 0)
    srv = server.Bridge(tmp_path, agent=getattr(request, "param", "codex"))
    addr, port = srv.server_address
    assert addr == "127.0.0.1"
    monkeypatch.setattr(server, "AUTHORITY", f"{addr}:{port}")
    monkeypatch.setattr(server, "ORIGIN", f"http://{addr}:{port}")
    monkeypatch.setattr(server, "find_spec", lambda name: True)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield srv
    srv.shutdown()
    srv.server_close()
    th.join()


def request(srv, path, body=None, headers=None):
    c = http.client.HTTPConnection(*srv.server_address, timeout=8)
    h = {"Origin": server.ORIGIN, "Content-Type": "application/json", **(headers or {})}
    c.request(
        "POST" if body is not None else "GET",
        path,
        None if body is None else json.dumps(body),
        h,
    )
    r = c.getresponse()
    code, data = r.status, json.loads(r.read())
    c.close()
    return code, data


def test_boundary(bridge):
    assert request(bridge, "/api/health")[1]["mode"] == "local_bridge"
    assert (
        request(bridge, "/api/health", headers={"Host": "untrusted.invalid"})[0] == 403
    )
    assert (
        request(bridge, "/api/sessions", {}, {"Origin": "https://untrusted.invalid"})[0]
        == 403
    )
    assert request(bridge, "/api/sessions", {}, {"Origin": "null"})[0] == 403
    assert request(bridge, "/api/submit/live", {})[0] == 404


def new(bridge):
    status, session = request(bridge, "/api/sessions", {"forum_url": URL})
    assert status == 201
    return "/api/sessions/" + session["session_id"]


def sync(bridge, path):
    return request(
        bridge, path + "/sync", {"forum_url": URL, "email": MAIL, "password": PASS}
    )


@pytest.mark.usefixtures("service")
@pytest.mark.parametrize("bridge", ["codex", "claude"], indirect=True)
def test_full_design_only_flow(bridge, reader, capsys, caplog, monkeypatch):
    adapter = bridge.adapter
    label = "Claude Code" if adapter == "claude_code" else "Codex"
    if adapter == "claude_code":
        monkeypatch.setattr(proposals, "claude_preflight", lambda: None)
        monkeypatch.setattr(author_review, "claude_request", author_review.request)
        monkeypatch.setattr(
            author_review, "request", lambda *a, **kw: pytest.fail("Codex invoked")
        )
    assert request(bridge, "/api/health")[1]["adapter"] == adapter
    assert (
        request(bridge, "/api/sessions", {"forum_url": URL, "agent": "other"})[0] == 409
    )
    path = new(bridge)
    code, v = sync(bridge, path)
    assert code == 200 and v["next"] == "triage" and v["agent"] == label
    assert "PRIVATE_" not in json.dumps(v)
    assert (
        request(
            bridge,
            path + "/step",
            {"action": "submit --live", "revision": v["revision"], "confirm": True},
        )[0]
        == 409
    )
    assert (
        request(
            bridge,
            path + "/step",
            {
                "action": "triage",
                "live": True,
                "revision": v["revision"],
                "confirm": True,
            },
        )[0]
        == 409
    )
    assert (
        request(
            bridge,
            path + "/step",
            {"action": "triage", "revision": "stale", "confirm": True},
        )[0]
        == 409
    )
    assert (
        request(
            bridge,
            path + "/step",
            {"action": "triage", "revision": v["revision"], "confirm": False},
        )[0]
        == 409
    )
    for action in [
        "triage",
        "confirm_issues",
        "plan_and_run",
        "review_drafts",
        "audit",
        "confirm_routes",
        "approve_dry_run",
    ]:
        assert v["next"] == action, v
        ids = [r["id"] for r in v["material"].get("issues", [])]
        code, v = request(
            bridge,
            path + "/step",
            {
                "action": action,
                "revision": v["revision"],
                "confirm": True,
                "issues": ids,
            },
        )
        assert code == 200, v
    (receipt,) = v["material"]["submissions"]
    assert v["next"] == "done" and v["material"]["posted"] == 0
    assert receipt["dry_run"] and receipt["pdf_hash"] is None
    c = http.client.HTTPConnection(*bridge.server_address, timeout=4)
    c.request("GET", path + "/events")
    r = c.getresponse()
    assert r.getheader("Content-Type") == "text/event-stream"
    assert r.readline().startswith(b"id: 1")
    event = json.loads(r.readline().removeprefix(b"data: "))
    root = Path(v["workspace"]) / ".rebuttal"
    session = bridge.sessions[path.rsplit("/", 1)[1]]
    state = session.flow.ctrl.view()
    assert state.research.workflow.author_adapter == adapter
    assert {d.adapter for d in state.dispatches.items.values()} == {adapter}
    expected = json.loads((root / "state/events.jsonl").read_bytes().splitlines()[0])
    assert (
        event["event_id"] == expected["event_id"]
        and event["new_state"] == expected["new_state"]
    )
    r.close()
    c.close()
    captured = capsys.readouterr()
    evidence = (
        captured.out + captured.err + caplog.text + str(os.environ)
    ).encode() + b"".join(f.read_bytes() for f in root.rglob("*") if f.is_file())
    assert all(s.encode() not in evidence for s in (MAIL, PASS, TOKEN))


def test_echoed_secret_not_archived(bridge, reader, tmp_path):
    reader.forum["content"]["echo"] = {"value": PASS}
    path = new(bridge)
    assert sync(bridge, path)[0] >= 400
    assert all(
        PASS.encode() not in f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()
    )


def test_stream_follows_appends_after_cursor(bridge, reader):
    path = new(bridge)
    session = bridge.sessions[path.rsplit("/", 1)[1]]
    before = len(session.project.workspace.log.read_bytes().splitlines())
    c = http.client.HTTPConnection(*bridge.server_address, timeout=4)
    c.request("GET", path + "/events", headers={"Last-Event-ID": str(before)})
    response = c.getresponse()
    try:
        assert response.readline().startswith(b": heartbeat")
        assert sync(bridge, path)[0] == 200
        for _ in range(15):
            line = response.readline()
            if line.startswith(b"id:"):
                assert int(line[3:]) == before + 1
                assert "event_id" in json.loads(
                    response.readline().removeprefix(b"data: ")
                )
                break
        else:
            pytest.fail("SSE did not deliver the newly appended event")
    finally:
        response.close()
        c.close()


def test_no_missing_dependency_leak(bridge, monkeypatch):
    path = new(bridge)
    monkeypatch.setattr(server, "find_spec", lambda name: None)
    code, msg = sync(bridge, path)
    assert code == 409 and "pip install" in msg["error"] and PASS not in str(msg)
