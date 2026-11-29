"""Use the real optional SDK, replacing HTTP transport before any socket opens."""

import json
from urllib.parse import parse_qs, urlsplit

import pytest

from rebuttalflow.outer_loop.ingestion import OpenReviewReadOnlyClient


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
