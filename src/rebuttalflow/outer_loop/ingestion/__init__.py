"""Anonymous OpenReview v2 and complete local JSON sources."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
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
                f"{self.base_url}/{collection}",
                params=params,
                timeout=(5, 30),
                allow_redirects=False,
            )
            if response.status_code in (401, 403):
                try:
                    body = response.json()
                except ValueError:
                    body = None
                challenge = (
                    response.status_code == 403
                    and isinstance(body, dict)
                    and body.get("name") == "ChallengeRequiredError"
                )
                raise StateError(
                    "openreview_challenge" if challenge else "openreview_access_denied",
                    "openreview",
                    "OpenReview requires browser verification (HTTP 403)"
                    if challenge
                    else f"OpenReview denied this read (HTTP {response.status_code})",
                    "Check author access in your own browser. Run rebuttal review sync FORUM_URL "
                    "in your personal terminal, then resume the workflow.",
                    5,
                )
            if 300 <= response.status_code < 400:
                raise ValueError("Unexpected redirect from OpenReview")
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

    def _client(self) -> Any:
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
        return factory(baseurl=self.base_url)

    @contextmanager
    def _session(self) -> Iterator[Any]:
        with self._client().session as session:
            session.trust_env = False  # never load .netrc authentication
            yield session

    def fetch(self, forum_id: str | None) -> ReviewData:
        if not forum_id:
            raise invalid("openreview.forum_id", "Configure the forum before fetching")
        try:
            with self._session() as session:
                [forum] = self._records(session, "notes", id=forum_id)
                if forum["id"] != forum_id:
                    raise ValueError("unexpected forum")
                invitations = self._records(session, "invitations", replyForum=forum_id)
                notes = self._records(session, "notes", forum=forum_id)
        except StateError:
            raise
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
    forum_id: str | None = None,
    flag: bool = False,
    dry_run: bool = False,
    actor: str = "controller",
    reason: str = "Fetch complete forum",
) -> dict[str, Any]:
    with project.session(dry_run=dry_run) as state:
        last = state.outer.reviews[-1] if state.outer.reviews else None
        head = last.snapshot_id if last else None
        configured = project.validate_config().openreview.forum_id
        if forum_id and (
            (configured and configured != forum_id)
            or (last and last.forum_id != forum_id)
        ):
            raise invalid("forum.id", "Cannot mix forums in one workspace")
        forum = forum_id or configured or (last.forum_id if last else None)
        if (
            last
            and last.source == "openreview-author-v2"
            and source.name == "openreview-v2"
        ):
            raise StateError(
                "author_view_required",
                "review.fetch",
                "Anonymous polling could hide author-only notes",
                "Refresh this workspace with rebuttal review sync FORUM_URL.",
                5,
            )
    if dry_run and source.network:
        return {
            "dry_run": True,
            "source": source.name,
            "forum_id": forum,
            "network_accessed": False,
        }
    data = source.fetch(forum)
    result = Reviews(project).ingest(
        data,
        source.name,
        head,
        flag=flag,
        dry_run=dry_run,
        actor=actor,
        reason=reason,
    )
    return {
        **result,
        "official_reviews": len(data.reviews),
        "discussion_notes": len(data.discussion),
    }
