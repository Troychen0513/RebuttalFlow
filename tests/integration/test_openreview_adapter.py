"""Use the real optional SDK, replacing HTTP transport before any socket opens."""

import json
from urllib.parse import parse_qs, urlsplit

import pytest

from rebuttalflow.controller.project import StateError
from rebuttalflow.outer_loop.ingestion import OpenReviewReadOnlyClient, fetch


def test_sdk_anonymous_paginated_get(monkeypatch):
    pytest.importorskip("openreview.api")
    import requests

    for key in ("OPENREVIEW_USERNAME", "OPENREVIEW_PASSWORD", "OPENREVIEW_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    calls = []

    def send(session, request, **kwargs):
        assert not session.trust_env and "Authorization" not in request.headers
        assert request.method == "GET"
        url = urlsplit(request.url)
        query = parse_qs(url.query)
        calls.append((url.path, query))
        key = url.path.removeprefix("/")
        if "id" in query:
            rows = [{"id": "p", "domain": "test"}]
        elif "after" in query:
            rows = []
        elif key == "notes":
            rows = [
                {
                    "id": "n",
                    "forum": "p",
                    "tcdate": 7,
                    "extra_wire_field": "preserved",
                    "signatures": ["R1"],
                    "invitations": ["Venue/-/Official_Review"],
                    "content": {"review": {"value": "A question?"}},
                }
            ]
        else:
            rows = [{"id": "Venue/-/Response", "edit": {"note": {"content": {}}}}]
        r = requests.Response()
        r.status_code = 200
        r._content = json.dumps({key: rows}).encode()
        return r

    monkeypatch.setattr(requests.Session, "send", send)
    fetched = OpenReviewReadOnlyClient("https://api2.openreview.net").fetch("p")
    assert (
        fetched.reviews[0]["extra_wire_field"] == "preserved"
        and fetched.reviews[0]["tcdate"] == 7
    )
    assert [p for p, q in calls] == [
        "/notes",
        "/invitations",
        "/invitations",
        "/notes",
        "/notes",
    ]
    assert calls[1][1]["replyForum"] == ["p"] and calls[-1][1]["after"] == ["n"]


@pytest.mark.parametrize(
    ("status", "body", "expected", "exit_code"),
    [
        (403, {"name": "ChallengeRequiredError"}, "openreview_challenge", 5),
        (403, {"name": "ForbiddenError"}, "openreview_access_denied", 5),
        (401, None, "openreview_access_denied", 5),
        (503, {"name": "ServerError"}, "fetch_failed", 1),
    ],
)
def test_interrupted_public_fetch_is_actionable_and_atomic(
    project, monkeypatch, status, body, expected, exit_code
):
    pytest.importorskip("openreview.api")
    import requests
    import yaml

    for key in ("OPENREVIEW_USERNAME", "OPENREVIEW_PASSWORD", "OPENREVIEW_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    cfg = project.validate_config()
    cfg.openreview.forum_id = "p"
    (project.workspace.root / "config.yaml").write_text(
        yaml.safe_dump(cfg.model_dump(mode="json"))
    )
    calls = []

    def send(session, request, **kwargs):
        assert request.method == "GET" and "Authorization" not in request.headers
        calls.append(urlsplit(request.url).path)
        r = requests.Response()
        if calls == ["/notes"]:
            r.status_code = 200
            r._content = b'{"notes":[{"id":"p"}]}'
        else:
            r.status_code = status
            r._content = (
                json.dumps({**body, "message": "untrusted-echo"}).encode()
                if body
                else b"<html>untrusted-echo</html>"
            )
        return r

    monkeypatch.setattr(requests.Session, "send", send)
    with pytest.raises(StateError) as caught:
        fetch(project, OpenReviewReadOnlyClient(str(cfg.openreview.api_base)))
    assert (caught.value.code, caught.value.exit_code) == (expected, exit_code)
    assert "untrusted-echo" not in str(caught.value)
    assert calls == ["/notes", "/invitations"]
    with project.session() as s:
        assert not s.outer.reviews
    assert not list((project.workspace.root / "raw_reviews").glob("snapshot_*"))
