"""Validate the wire contract without a socket, secrets store or OpenReview session."""

import json
import sys
from types import SimpleNamespace

import pytest
import typer

from rebuttalflow.cli import publish_cmd
from rebuttalflow.controller.project import StateError
from rebuttalflow.publisher import transport


@pytest.mark.parametrize("status", [200, 307, 503])
def test_fixed_origin_no_redirect_or_retries(monkeypatch, status):
    calls = []

    class Connection:
        def __init__(self, host, *, timeout):
            assert host == "api2.openreview.net" and 0 < timeout <= 30

        def request(self, method, path, *, body, headers):
            calls.append((method, path, json.loads(body), headers))

        def getresponse(self):
            return SimpleNamespace(
                status=status, read=lambda _: b'{"note":{"id":"offline"}}'
            )

        def close(self):
            pass

    monkeypatch.setattr(transport, "HTTPSConnection", Connection)
    monkeypatch.setenv("OPENREVIEW_PUBLISHER_TOKEN", "offline-token")
    payload = {"note": {"content": {"reply": {"value": "Line one.\r\nLine two."}}}}
    if status == 200:
        assert transport.send(transport.credential(), payload) == {
            "note": {"id": "offline"}
        }
    else:
        with pytest.raises(ValueError):
            transport.send(transport.credential(), payload)
    assert calls == [
        (
            "POST",
            "/notes/edits",
            payload,
            {
                "Content-Type": "application/json",
                "Authorization": "Bearer offline-token",
            },
        )
    ]


def test_invalid_token_rejected_without_connection(monkeypatch):
    monkeypatch.setenv("OPENREVIEW_PUBLISHER_TOKEN", "invalid\nheader")
    with pytest.raises(StateError) as err:
        transport.credential()
    assert err.value.exit_code == 5 and "header" not in str(err.value)


def test_launcher_forwards_neither_secrets_nor_project_import_paths(
    project, monkeypatch
):
    monkeypatch.setenv("OPENREVIEW_PUBLISHER_TOKEN", "synthetic")
    monkeypatch.setenv("PYTHONPATH", "/untrusted")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True)
    calls = []

    def capture(argv, **opts):
        calls.append((argv, opts))
        return SimpleNamespace(returncode=5)

    monkeypatch.setattr(publish_cmd.subprocess, "run", capture)
    ctx = SimpleNamespace(obj=SimpleNamespace(project=project, dry_run=False))
    with pytest.raises(typer.Exit) as stop:
        publish_cmd.submit_cmd(ctx, "offline-id", live=True)
    assert stop.value.exit_code == 5
    [(argv, opts)] = calls
    assert argv == [
        sys.executable,
        "-I",
        "-m",
        "rebuttalflow.cli.publish_cmd",
        str(project.workspace.project_dir),
        "offline-id",
    ]
    assert opts["cwd"] == "/" and set(opts["env"]) <= {"HOME", "LANG"}
