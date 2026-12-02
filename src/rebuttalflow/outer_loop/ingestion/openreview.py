"""Read official review notes only, from an export or the fixed API v2 endpoint."""

import json
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def forum_id(url: str) -> str:
    parts = urlsplit(url)
    ids = parse_qs(parts.query).get("id", [])
    if (
        parts.scheme != "https"
        or parts.netloc != "openreview.net"
        or parts.path != "/forum"
        or len(ids) != 1
        or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", ids[0])
    ):
        raise ValueError("Expected https://openreview.net/forum?id=FORUM_ID")
    return ids[0]


def fetch_reviews(url: str, token: str | None = None) -> dict[str, Any]:
    ident = forum_id(url)
    query = urlencode({"id": ident, "details": "directReplies"})
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        with build_opener(NoRedirect()).open(
            Request("https://api2.openreview.net/notes?" + query, headers=headers),
            timeout=15,
        ) as res:
            raw = res.read(16 * 1024 * 1024 + 1)
        if len(raw) > 16 * 1024 * 1024:
            raise ValueError("Forum exceeds import limit; use a local review export")
        result = json.loads(raw)
        (root,) = result["notes"]
        if root["id"] != ident:
            raise ValueError("Forum ID mismatch")
        return {"forum": {"id": ident}, "reviews": root["details"]["directReplies"]}
    except (
        HTTPError,
        URLError,
        TimeoutError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
    ) as exc:
        status = getattr(exc, "code", None)
        raise ValueError(
            f"OpenReview read failed ({status or 'invalid or unavailable forum'}); use an authorized local JSON export or paste the official reviews"
        ) from None


def official(note: dict[str, Any]) -> bool:
    invites = note.get("invitations", [])
    return isinstance(invites, list) and any(
        isinstance(inv, str) and inv.endswith(("/Official_Review", "/Review"))
        for inv in invites
    )


def review_rows(
    notes: list[dict[str, Any]], forum: str | None
) -> tuple[list[dict[str, Any]], str]:
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for note in notes:
        if not official(note):
            continue
        if not forum:
            forum = note.get("forum")
        if (
            not forum
            or note.get("forum") != forum
            or not isinstance(note.get("id"), str)
            or note["id"] in seen
        ):
            raise ValueError("Mixed forums or duplicate review note")
        seen.add(note["id"])
        content = note.get("content")
        if not isinstance(content, dict) or not content:
            raise ValueError("Missing OpenReview note content")
        values = {
            k: v.get("value") if isinstance(v, dict) else v for k, v in content.items()
        }
        text = "\n\n".join(f"{k}:\n{v}" for k, v in values.items() if v is not None)
        rows.append(
            {
                "reviewer_id": f"R{len(rows) + 1}",
                "raw_text": text,
                "source_note_id": note["id"],
                "rating": values.get(
                    "rating", values.get("overall_rating", values.get("recommendation"))
                ),
                "confidence": values.get("confidence"),
            }
        )
    if not rows or not forum:
        raise ValueError(
            "No official reviews visible; use an authorized local review export"
        )
    return rows, forum
