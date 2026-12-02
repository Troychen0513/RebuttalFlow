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


