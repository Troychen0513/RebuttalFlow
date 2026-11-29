import json
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from test_outer_loop import FIXTURE

from rebuttalflow.controller.project import StateError
from rebuttalflow.controller.reviews import Reviews
from rebuttalflow.models.review import ReviewData
from rebuttalflow.outer_loop import ingestion


def test_public_adapter_with_mock_sdk(project, monkeypatch):
    for name in ("OPENREVIEW_USERNAME", "OPENREVIEW_PASSWORD", "OPENREVIEW_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    calls = []

    class Session:
        def get(self, url, *, params, timeout, allow_redirects):
            assert not allow_redirects
            assert not self.trust_env
            calls.append((url.rsplit("/", 1)[1], dict(params)))
            if "id" in params:
                result = {"notes": [{"id": params["id"]}]}
            elif "replyForum" in params:
                result = {"invitations": []}
            elif "after" in params:
                result = {"notes": []}
            else:
                result = {
                    "notes": [
                        {"id": "paper"},
                        {"id": "old", "ddate": 123},
                        {
                            "id": "review",
                            "invitations": ["X/-/Assessment"],
                            "signatures": ["r"],
                            "content": {},
                            "tcdate": 7,
                        },
                        {
                            "id": "comment",
                            "invitations": ["X/-/Comment"],
                            "content": {},
                        },
                    ]
                }
            return SimpleNamespace(
                status_code=200, json=lambda: result, raise_for_status=lambda: None
            )

    class Client:
        def __init__(self, *, baseurl):
            self.session = nullcontext(Session())

    monkeypatch.setattr(
        ingestion,
        "import_module",
        lambda name: SimpleNamespace(OpenReviewClient=Client),
    )
    adapter = ingestion.OpenReviewReadOnlyClient(
        "https://api2.openreview.net/", "X/-/Assessment"
    )
    assert (
        ingestion.fetch(project, adapter, dry_run=True)["network_accessed"] is False
        and not calls
    )
    data = adapter.fetch("paper")
    assert [n["id"] for n in data.reviews] == ["review"] and [
        n["id"] for n in data.discussion
    ] == ["comment"]
    assert [c for c, _ in calls] == ["notes", "invitations", "notes", "notes"]
    assert calls[-1][1]["after"] == "comment" and data.reviews[0]["tcdate"] == 7
    monkeypatch.setenv("OPENREVIEW_PASSWORD", "not-to-be-used")
    with pytest.raises(StateError, match="credential"):
        adapter.fetch("paper")


def test_ambiguous_partial_or_foreign_fetch_rejected(project):
    repo = Reviews(project)
    with pytest.raises(StateError, match="No review snapshot"):
        repo.raw()
    data = json.loads((FIXTURE / "reviews.json").read_text())
    first = repo.ingest(ReviewData.model_validate(data), "mock", None)
    for mutate in [
        lambda d: d["reviews"][0].pop("signatures"),
        lambda d: d["reviews"][0].update(forum="other"),
        lambda d: d["reviews"].append({**d["reviews"][0], "mdate": 100}),
        lambda d: d["forum"].update(id=""),
    ]:
        obj = json.loads(json.dumps(data))
        mutate(obj)
        with pytest.raises(StateError):
            repo.ingest(ReviewData.model_validate(obj), "mock", first["snapshot_id"])
    with pytest.raises(StateError, match="Another fetch"):
        repo.ingest(ReviewData.model_validate(data), "mock", None)
    assert len(list((project.workspace.root / "raw_reviews").glob("snapshot_*"))) == 1


def test_missing_optional_sdk_does_not_affect_offline_path(project, monkeypatch):
    for name in ("OPENREVIEW_USERNAME", "OPENREVIEW_PASSWORD", "OPENREVIEW_TOKEN"):
        monkeypatch.delenv(name, raising=False)

    def missing(_):
        raise ModuleNotFoundError

    monkeypatch.setattr(ingestion, "import_module", missing)
    assert ingestion.fetch(
        project, ingestion.LocalJsonReviewSource(FIXTURE / "reviews.json")
    )["added"]
    with pytest.raises(StateError) as err:
        ingestion.OpenReviewReadOnlyClient("https://api2.openreview.net").fetch(
            "paper01"
        )
    assert err.value.code == "missing_dependency"


def test_identical_content_still_records_author_visibility(project):
    data = ingestion.LocalJsonReviewSource(FIXTURE / "reviews.json").fetch(None)
    reviews = Reviews(project)
    public = reviews.ingest(data, "openreview-v2", None)
    private = reviews.ingest(data, "openreview-author-v2", public["snapshot_id"])
    assert (
        not private["deduplicated"]
        and reviews.raw()[0].source == "openreview-author-v2"
    )
    assert reviews.ingest(data, "openreview-author-v2", private["snapshot_id"])[
        "deduplicated"
    ]
