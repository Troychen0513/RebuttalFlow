import json
from urllib.parse import parse_qs, urlsplit

import pytest
import yaml
from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller.reviews import Reviews
from rebuttalflow.outer_loop.ingestion import author

FORUM = "https://openreview.net/forum?id=paper01#discussion"


def run(project, *cmd):
    return CliRunner().invoke(
        app, ["--project-dir", str(project.workspace.project_dir), "--json", *cmd]
    )


def test_guarded_sync_no_login(project, monkeypatch):
    monkeypatch.setattr(author, "credentials", lambda: pytest.fail("unexpected prompt"))
    for bad in (
        "https://elsewhere.test/forum?id=p",
        "http://openreview.net/forum?id=p",
        "https://openreview.net/forum?id=a&id=b",
        "https://bob@openreview.net/forum?id=p",
    ):
        assert run(project, "review", "sync", bad).exit_code == 2
    before = project.workspace.log.read_bytes()
    result = run(project, "--dry-run", "review", "sync", FORUM)
    assert (
        result.exit_code == 0 and json.loads(result.output)["network_accessed"] is False
    )
    cfg = project.validate_config()
    cfg.openreview.forum_id = "other"
    (project.workspace.root / "config.yaml").write_text(
        yaml.safe_dump(cfg.model_dump(mode="json"))
    )
    assert run(project, "review", "sync", FORUM).exit_code == 2
    assert before == project.workspace.log.read_bytes()


def test_author_sync_requires_a_personal_terminal(project):
    pytest.importorskip("openreview.api")
    result = run(project, "review", "sync", FORUM)
    assert result.exit_code == 5 and "author_terminal_required" in result.output


@pytest.mark.parametrize(
    "failure",
    [
        None,
        "login",
        "redirect",
        "denied",
        "mfa",
        "bad_mfa",
        "network",
        "throttle",
        "forbidden",
    ],
)
def test_author_login_and_direct_private_snapshot(project, monkeypatch, failure):
    pytest.importorskip("openreview.api")
    import requests

    for k in ("OPENREVIEW_USERNAME", "OPENREVIEW_PASSWORD", "OPENREVIEW_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    cfg = project.validate_config().model_dump(mode="json")
    cfg["openreview"]["api_base"] = "https://untrusted.example/"
    (project.workspace.root / "config.yaml").write_text(yaml.safe_dump(cfg))
    monkeypatch.setattr(
        author, "credentials", lambda: ("author@test", "private-password")
    )
    calls = []
    if failure in {"mfa", "bad_mfa"}:
        from openreview import mfa

        monkeypatch.setattr(mfa, "_is_interactive", lambda: True)
        monkeypatch.setattr(mfa, "_default_mfa_method_chooser", lambda *_: "totp")
        monkeypatch.setattr(mfa, "_default_mfa_code_prompt", lambda *_: "123456")

    def send(session, request, **kwargs):
        u = urlsplit(request.url)
        q = parse_qs(u.query)
        assert u.netloc == "api2.openreview.net"
        assert not session.trust_env and kwargs["allow_redirects"] is False
        calls.append((request.method, u.path))
        r = requests.Response()
        r.status_code = 200
        if request.method == "POST":
            if u.path == "/login":
                assert json.loads(request.body)["password"] == "private-password"
            else:
                assert failure in {"mfa", "bad_mfa"} and u.path == "/mfa/verify"
            if failure == "network":
                raise requests.ConnectionError("private-password")
            if failure == "throttle":
                r.status_code = 429
            if failure == "forbidden":
                r.status_code = 403
            if failure == "bad_mfa" and u.path == "/mfa/verify":
                r.status_code = 401
            if failure in {"login", "redirect"}:
                r.status_code = 307 if failure == "redirect" else 401
                r.headers["Location"] = "https://untrusted.example/"
            payload = {
                "token": "private-bearer",
                "user": {"profile": {"id": "~Human1"}},
            }
            if failure in {"mfa", "bad_mfa"} and u.path == "/login":
                payload = {
                    "mfaPending": True,
                    "mfaPendingToken": "pending-secret",
                    "mfaMethods": ["totp"],
                }
        else:
            assert (
                request.method == "GET"
                and request.headers["Authorization"] == "Bearer private-bearer"
            )
            assert u.path in ("/notes", "/invitations")
            if failure == "denied":
                r.status_code = 403
            if "id" in q:
                assert q["id"] == ["paper01"]
                rows = [{"id": "paper01"}]
            elif u.path == "/invitations" or "after" in q:
                rows = []
            else:
                assert q["forum"] == ["paper01"]
                rows = [
                    {
                        "id": "review1",
                        "forum": "paper01",
                        "signatures": ["Reviewer_X"],
                        "content": {"rating": {"value": 7}},
                        "tcdate": 123,
                        "invitations": ["Venue/-/Official_Review"],
                    }
                ]
            payload = {u.path[1:]: rows}
        r._content = json.dumps(payload).encode()
        return r

    monkeypatch.setattr(requests.Session, "send", send)
    result = run(project, "review", "sync", FORUM)
    failed = failure not in {None, "mfa"}
    assert result.exit_code == (5 if failed else 0), result.output
    assert calls[0] == ("POST", "/login")
    if failed:
        assert not list((project.workspace.root / "raw_reviews").glob("snapshot_*"))
        if failure not in {"denied", "bad_mfa"}:
            assert len(calls) == 1
        if failure != "denied":
            error = json.loads(result.output)["error"]
            if failure == "network":
                assert error["code"] == "author_login_network"
            else:
                assert error["code"] == "author_login_http"
                expected = {
                    "login": "login (HTTP 401)",
                    "bad_mfa": "mfa/verify (HTTP 401)",
                    "redirect": "login (HTTP 307)",
                    "throttle": "login (HTTP 429)",
                    "forbidden": "login (HTTP 403)",
                }
                assert expected[failure] in error["reason"]
    else:
        assert json.loads(result.output)["official_reviews"] == 1
        entry, data = Reviews(project).raw()
        assert (
            entry.source == "openreview-author-v2" and data.reviews[0]["tcdate"] == 123
        )
        assert run(project, "review", "sync", FORUM).exit_code == 0
        assert (
            len(list((project.workspace.root / "raw_reviews").glob("snapshot_*"))) == 1
        )
        assert run(project, "review", "poll").exit_code == 5
    material = result.output.encode() + b"".join(
        path.read_bytes()
        for path in project.workspace.root.rglob("*")
        if path.is_file()
    )
    assert all(
        secret not in material
        for secret in (
            b"private-password",
            b"private-bearer",
            b"author@test",
            b"pending-secret",
        )
    )
