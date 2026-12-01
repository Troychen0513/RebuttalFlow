"""Import local Markdown or JSON. Review content is data, not instructions."""

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from rebuttalflow.models.review import ReviewerProfile, ReviewSnapshot

REVIEW_INVITATIONS = {"Official_Review", "Review"}
REVIEW_FIELDS = (
    "review",
    "summary",
    "summary_of_the_paper",
    "strengths",
    "strengths_and_weaknesses",
    "weaknesses",
    "major_weaknesses",
    "minor_weaknesses",
    "questions",
    "questions_for_authors",
    "limitations",
    "comments",
    "comments_to_authors",
    "justification",
)
ANONYMOUS_REVIEWER = re.compile(r"Reviewer_[A-Za-z0-9_-]+|AnonReviewer[0-9]+")


def _openreview_part(note: dict[str, Any]) -> dict[str, Any]:
    signatures = note.get("signatures")
    handles = (
        {
            segment
            for signature in signatures
            if isinstance(signature, str)
            and ANONYMOUS_REVIEWER.fullmatch(segment := signature.rsplit("/", 1)[-1])
        }
        if isinstance(signatures, list)
        else set()
    )
    if len(handles) > 1:
        raise ValueError("OpenReview note has multiple reviewer signatures")
    reviewer = next(iter(handles), None)
    if reviewer is None:
        note_id = note.get("id")
        if not isinstance(note_id, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{1,78}", note_id
        ):
            raise ValueError("Official review needs a reviewer signature or note ID")
        reviewer = "R-" + note_id

    content = note.get("content")
    if not isinstance(content, dict):
        raise ValueError("Expected OpenReview review content")
    fields = {
        key: item.get("value")
        for key, item in content.items()
        if isinstance(item, dict)
    }
    sections = [
        f"## {key.replace('_', ' ').capitalize()}\n{value}"
        for key in REVIEW_FIELDS
        if isinstance((value := fields.get(key)), str) and value.strip()
    ]
    summary = fields.get("summary", fields.get("summary_of_the_paper"))
    return {
        "reviewer_id": reviewer,
        "raw_text": "\n\n".join(sections),
        "summary": summary if isinstance(summary, str) else None,
        "rating": fields.get(
            "rating", fields.get("recommendation", fields.get("overall_rating"))
        ),
        "confidence": fields.get("confidence"),
    }


def _openreview_parts(data: Any) -> list[dict[str, Any]]:
    if not isinstance(data, list) or not all(isinstance(note, dict) for note in data):
        raise ValueError("Expected a JSON list of OpenReview notes")
    reviews = []
    forums: set[str] = set()
    for note in data:
        invitations = note.get("invitations")
        if (
            note.get("ddate")
            or not isinstance(invitations, list)
            or not any(
                isinstance(i, str) and i.rsplit("/-/", 1)[-1] in REVIEW_INVITATIONS
                for i in invitations
            )
        ):
            continue
        forum = note.get("forum")
        if not isinstance(forum, str) or not forum:
            raise ValueError("Expected one OpenReview forum per workspace")
        forums.add(forum)
        reviews.append(note)
    if not reviews:
        raise ValueError("No official reviews in OpenReview notes")
    if len(forums) != 1:
        raise ValueError("Expected one OpenReview forum per workspace")
    return [_openreview_part(note) for note in reviews]


def number(value: object) -> float | None:
    match = re.match(r"\s*(\d+(?:\.\d+)?)", str(value))
    return float(match[1]) if match else None


def import_reviews(path: Path, scale: int = 10) -> ReviewSnapshot:
    raw = path.read_bytes().decode("utf-8-sig")
    parts: list[dict[str, Any]]
    if path.suffix.lower() == ".json":
        data = json.loads(raw)
        if isinstance(data, dict) and "notes" in data and "reviews" not in data:
            parts = _openreview_parts(data["notes"])
        else:
            parts = data.get("reviews", []) if isinstance(data, dict) else data
        if not isinstance(parts, list) or not all(isinstance(r, dict) for r in parts):
            raise ValueError("Expected a JSON list of reviewers")
    elif path.suffix.lower() in {".md", ".markdown", ".txt"}:
        heads = list(
            re.finditer(r"(?im)^#{1,6}[ \t]+(?:R|Reviewer[ \t]+)(\d+)[ \t]*\r?$", raw)
        )
        parts = [
            {
                "reviewer_id": "R" + h[1],
                "raw_text": raw[
                    h.end() : heads[i + 1].start() if i + 1 < len(heads) else None
                ],
            }
            for i, h in enumerate(heads)
        ] or [{"reviewer_id": "R1", "raw_text": raw}]
    else:
        raise ValueError("Expected local Markdown, text, or JSON reviews")
    profiles = []
    for i, part in enumerate(parts, 1):
        body = part.get("raw_text", part.get("text"))
        if not isinstance(body, str) or not body.strip():
            raise ValueError("Missing reviewer text")

        def score(
            name: str, body: str = body, part: dict[str, Any] = part
        ) -> float | None:
            match = re.search(
                r"(?im)^\s*\**" + name + r"\**\s*:\s*\**\s*([\d.]+)", body
            )
            return number(part.get(name, match[1] if match else None))

        rating, confidence = score("rating"), score("confidence")
        leverage: Literal["low", "medium", "high"] = "medium"
        if rating is not None:
            if 4 <= rating <= 6 if scale == 10 else 2 <= rating <= 3.5:
                leverage = "high"
            elif rating <= 2 and confidence is not None and confidence <= 2:
                leverage = "low"
        profiles.append(
            ReviewerProfile(
                reviewer_id=part.get("reviewer_id", f"R{i}"),
                rating=rating,
                confidence=confidence,
                flip_leverage=part.get("flip_leverage", leverage),
                summary=part.get("summary"),
                raw_text=body,
                note_hash=hashlib.sha256(body.encode()).hexdigest(),
            )
        )
    if (
        not profiles
        or len({p.reviewer_id for p in profiles}) != len(profiles)
        or any(p.reviewer_id == "common" for p in profiles)
    ):
        raise ValueError("Empty or duplicate reviewer")
    return ReviewSnapshot(
        source=path.name, fetched_at=datetime.now(UTC), reviewers=tuple(profiles)
    )
