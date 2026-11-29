"""Anonymous OpenReview v2 and complete local JSON sources."""

import os
from importlib import import_module
from pathlib import Path
from typing import Any, Literal, Protocol

from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.reviews import Reviews, invalid
from rebuttalflow.models.review import ReviewData


class ReviewSource(Protocol):
    name: str
    network: bool

    def fetch(self, forum_id: str | None) -> ReviewData: ...


class LocalJsonReviewSource:
    name = "local-json"
    network = False

    def __init__(self, path: Path):
        self.path = path

    def fetch(self, forum_id: str | None) -> ReviewData:
        return ReviewData.model_validate_json(self.path.read_bytes())


class OpenReviewReadOnlyClient:
    name = "openreview-v2"
    network = True

    def __init__(self, base_url: str, review_invitation: str | None = None):
        self.base_url = base_url.rstrip("/")
        self.review_invitation = review_invitation

    def _records(
        self, session: Any, collection: Literal["notes", "invitations"], **filters: str
    ) -> list[dict[str, Any]]:
        # Preserve the wire JSON: SDK Note.to_json() drops tcdate and unknown fields.
        records: list[dict[str, Any]] = []
        seen = set[str]()
        params: dict[str, str | int] = {**filters, "sort": "id", "limit": 1000}
        while True:
            response = session.get(
                f"{self.base_url}/{collection}", params=params, timeout=(5, 30)
            )
            response.raise_for_status()
            page = response.json()[collection]
            if not isinstance(page, list) or any(
                not isinstance(row, dict) or not isinstance(row.get("id"), str)
                for row in page
            ):
                raise ValueError("invalid OpenReview collection")
            if not page:
                return records
            records.extend(page)
            if "id" in filters:
                return records
            cursor = page[-1]["id"]
            if cursor in seen:
                raise ValueError("non-advancing pagination")
            seen.add(cursor)
            params["after"] = cursor

    def fetch(self, forum_id: str | None) -> ReviewData:
        if not forum_id:
            raise invalid("openreview.forum_id", "Configure the forum before fetching")
        if any(
            os.environ.get(k)
            for k in ("OPENREVIEW_USERNAME", "OPENREVIEW_PASSWORD", "OPENREVIEW_TOKEN")
        ):
            raise StateError(
                "credential_isolation",
                "environment",
                "OpenReview credential present",
                "Run in a credential-free environment.",
            )
        try:
            factory = import_module("openreview.api").OpenReviewClient
        except ImportError as exc:
            raise StateError(
                "missing_dependency",
                "openreview-py",
                "Optional OpenReview adapter is not installed",
                "Install the openreview extra or use --local.",
            ) from exc
        try:
            client = factory(baseurl=self.base_url)
            with client.session as session:
                session.trust_env = False  # never load .netrc authentication
                [forum] = self._records(session, "notes", id=forum_id)
                if forum["id"] != forum_id:
                    raise ValueError("unexpected forum")
                invitations = self._records(session, "invitations", replyForum=forum_id)
                notes = self._records(session, "notes", forum=forum_id)
        except Exception as exc:
            raise StateError(
                "fetch_failed",
                "openreview",
                "Read-only forum fetch did not complete",
                "Check public visibility, forum ID and connectivity. No partial snapshot was saved.",
            ) from exc
        reviews: list[dict[str, Any]] = []
        discussion: list[dict[str, Any]] = []
        for n in notes:
            if n["id"] == forum_id or n.get("ddate"):
                continue
            invites = n.get("invitations", [])
            if not isinstance(invites, list) or not all(
                isinstance(i, str) for i in invites
            ):
                raise invalid("invitations", "Expected invitation IDs on each note")
            match = (
                self.review_invitation in invites
                if self.review_invitation
                else any(
                    i.rsplit("/", 1)[-1].casefold().replace("_", " ")
                    in {"official review", "review"}
                    for i in invites
                )
            )
            (reviews if match else discussion).append(n)
        return ReviewData(
            forum=forum, reviews=reviews, discussion=discussion, invitations=invitations
        )


def fetch(
    project: Project,
    source: ReviewSource,
    *,
    flag: bool = False,
    dry_run: bool = False,
    actor: str = "controller",
    reason: str = "Fetch complete forum",
) -> dict[str, Any]:
    with project.session(dry_run=dry_run) as state:
        head = state.outer.reviews[-1].snapshot_id if state.outer.reviews else None
        forum = project.validate_config().openreview.forum_id
    if dry_run and source.network:
        return {
            "dry_run": True,
            "source": source.name,
            "forum_id": forum,
            "network_accessed": False,
        }
    return Reviews(project).ingest(
        source.fetch(forum),
        source.name,
        head,
        flag=flag,
        dry_run=dry_run,
        actor=actor,
        reason=reason,
    )
