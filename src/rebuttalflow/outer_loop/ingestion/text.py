"""Import local Markdown or JSON. Review content is data, not instructions."""

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from markdown_it import MarkdownIt

from rebuttalflow.models.review import ReviewerProfile, ReviewSnapshot
from rebuttalflow.models.workspace import ReviewScales, Scale, ScoreScale, scale_spec

NUM = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)"
SCORE = re.compile(
    rf"({NUM})(?:\s*/\s*({NUM}))?(?:\s*(?::\s*.+|\([^)]+\)|\s[-–]\s.+))?"
)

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
    if not isinstance(content, dict) or not content:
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
        "source_note_id": note.get("id"),
        "domain": note.get("domain"),
        "forum": note.get("forum"),
        "raw_text": "\n\n".join(sections),
        "summary": summary if isinstance(summary, str) else None,
        "rating": fields.get(
            "rating", fields.get("recommendation", fields.get("overall_rating"))
        ),
        "confidence": fields.get("confidence"),
    }


def _looks_like_openreview_note(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and {"forum", "invitations", "content"} <= value.keys()
        and not {"raw_text", "text"} & value.keys()
    )


def _is_official_review(note: dict[str, Any]) -> bool:
    invitations = note.get("invitations")
    return (
        not note.get("ddate")
        and isinstance(invitations, list)
        and any(
            isinstance(i, str) and i.rsplit("/-/", 1)[-1] in REVIEW_INVITATIONS
            for i in invitations
        )
    )


def _openreview_parts(data: Any) -> list[dict[str, Any]]:
    if not isinstance(data, list) or not all(isinstance(note, dict) for note in data):
        raise ValueError("Expected a JSON list of OpenReview notes")
    reviews: list[dict[str, Any]] = []
    for note in data:
        if _is_official_review(note):
            reviews.append(note)
        forum, details = note.get("forum"), note.get("details")
        if (
            note.get("ddate")
            or forum != note.get("id")
            or not isinstance(details, dict)
        ):
            continue
        replies = details.get("replies", [])
        if not isinstance(replies, list) or not all(
            isinstance(r, dict) for r in replies
        ):
            raise ValueError("Expected a JSON list in OpenReview details.replies")
        for reply in replies:
            if _is_official_review(reply):
                if not forum or reply.get("forum") != forum:
                    raise ValueError(
                        "OpenReview review must match its submission forum"
                    )
                reviews.append(reply)

    if not reviews:
        raise ValueError("No official reviews in OpenReview notes")
    forums: set[str] = set()
    parts: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    for note in reviews:
        forum = note.get("forum")
        if not isinstance(forum, str) or not forum:
            raise ValueError("Expected one OpenReview forum per workspace")
        forums.add(forum)
        part = _openreview_part(note)
        note_id = note.get("id")
        if isinstance(note_id, str):
            if note_id in by_id:
                if part != by_id[note_id]:
                    raise ValueError("Conflicting OpenReview note: " + note_id)
                continue
            by_id[note_id] = part
        parts.append(part)
    if len(forums) != 1:
        raise ValueError("Expected one OpenReview forum per workspace")
    return parts


def read_score(
    part: dict[str, Any], body: str, name: str, rubric: ScoreScale, owner: str
) -> tuple[str | None, float | None]:
    header = (
        "(?:rating|overall rating|recommendation)" if name == "rating" else "confidence"
    )
    field = re.search(
        r"(?im)^[ \t]*\**"
        + header
        + r"\**[ \t]*(?::[ \t]*\**[ \t]*(?:\r?\n)?|\r?\n)[ \t]*(.+)$",
        body,
    )
    value = part.get(name, field[1].strip().strip("*").strip() if field else None)
    if value is None:
        return None, None
    raw = str(value)
    label = raw.strip()
    if label in rubric.labels:
        return raw, rubric.labels[label]
    match = SCORE.fullmatch(label)
    if not match:
        raise ValueError(
            f"{owner}.{name}: unrecognized score; declare its label with --score-config"
        )
    n = float(match[1])
    if match[2] and float(match[2]) != rubric.max:
        raise ValueError(
            f"{owner}.{name}: denominator does not match configured maximum {rubric.max:g}"
        )
    if not rubric.min <= n <= rubric.max:
        raise ValueError(
            f"{owner}.{name}: score outside [{rubric.min:g}, {rubric.max:g}]"
        )
    return raw, n


def _reviewer_headings(raw: str, markdown: bool) -> list[re.Match[str]]:
    pattern = re.compile(r"(?im)^#{1,6}[ \t]+(?:R|Reviewer[ \t]+)(\d+)[ \t]*\r?$")
    heads = list(pattern.finditer(raw))
    if not (markdown and heads):
        return heads
    # Markdown token maps use line numbers. Slice the original text to preserve quotes.
    starts = [0, *(m.end() for m in re.finditer(r"\r\n?|\n", raw))]
    headings = {
        starts[t.map[0]]
        for t in MarkdownIt("commonmark").parse(raw)
        if t.type == "heading_open" and t.level == 0 and t.map is not None
    }
    return [h for h in heads if h.start() in headings]


def import_reviews(
    path: Path,
    scale: Scale | None = None,
    confidence_scale: Scale = 5,
    *,
    payload: dict[str, Any] | None = None,
    pasted: str | None = None,
) -> ReviewSnapshot:
    raw = (
        ""
        if payload is not None
        else pasted
        if pasted is not None
        else path.read_bytes().decode("utf-8-sig")
    )
    forum: str | None = None
    parts: list[dict[str, Any]]
    if path.suffix.lower() == ".json" or payload is not None:
        data = payload if payload is not None else json.loads(raw)
        if _looks_like_openreview_note(data):
            data = {"notes": [data]}
        records = (
            data.get("reviews", data.get("notes", []))
            if isinstance(data, dict)
            else data
        )
        if not isinstance(records, list) or not all(
            isinstance(r, dict) for r in records
        ):
            raise ValueError("Expected a JSON list of reviewers")
        parts = records
        native = (
            isinstance(data, dict)
            and "notes" in data
            or any(_looks_like_openreview_note(n) for n in parts)
        )
        if native or payload is not None:
            parts = _openreview_parts(parts)
            forum = parts[0]["forum"]
            root = data.get("forum") if isinstance(data, dict) else None
            if isinstance(root, dict) and root.get("id") != forum:
                raise ValueError("OpenReview forum ID mismatch")
            if isinstance(data, dict) and "reviews" in data:
                for idx, row in enumerate(parts, 1):
                    row["reviewer_id"] = f"R{idx}"
            if scale is None and any(r["rating"] is not None for r in parts):
                if all(r["domain"] == "NeurIPS.cc/2026/Conference" for r in parts):
                    scale = 6
                else:
                    raise ValueError(
                        "Unknown venue rubric: use --rating-scale or --score-config"
                    )
    elif path.suffix.lower() in {".md", ".markdown", ".txt"}:
        heads = _reviewer_headings(raw, markdown=path.suffix.lower() != ".txt")
        parts = [
            {
                "reviewer_id": "R" + h[1],
                "raw_text": raw[
                    h.end() : heads[i + 1].start() if i + 1 < len(heads) else None
                ],
            }
            for i, h in enumerate(heads)
        ]
        if not parts:
            boundaries = list(
                re.finditer(
                    r"(?im)^(?:(?P<review>Official Review(?: of (?:Submission|Paper)\s*#?\d+)? by Reviewer[ \t]+[\w-]+)"
                    r"|(?:Official Comment|Author Rebuttal|Rebuttal|Meta[- ]Review|(?:Paper )?Decision)(?: by [^\r\n]+| of (?:Paper|Submission)[^\r\n]*)?)[ \t]*\r?$",
                    raw,
                )
            )
            for i, head in enumerate(boundaries):
                if head["review"]:
                    end = (
                        boundaries[i + 1].start()
                        if i + 1 < len(boundaries)
                        else len(raw)
                    )
                    parts.append(
                        {
                            "reviewer_id": f"R{len(parts) + 1}",
                            "raw_text": raw[head.start() : end],
                        }
                    )
            if not parts and (boundaries or re.search(r"(?im)^official review\b", raw)):
                raise ValueError(
                    "No unambiguous official review sections; use a JSON export or explicit # R1 headings"
                )
            if not parts:
                parts = [{"reviewer_id": "R1", "raw_text": raw}]
    else:
        raise ValueError("Expected local Markdown, text, or JSON reviews")
    scale = 10 if scale is None else scale
    scales = ReviewScales(rating_scale=scale, confidence_scale=confidence_scale)
    rating_spec, confidence_spec = scale_spec(scale), scale_spec(confidence_scale)
    profiles = []
    for i, part in enumerate(parts, 1):
        body = part.get("raw_text", part.get("text"))
        if not isinstance(body, str) or not body.strip():
            raise ValueError("Missing reviewer text")

        owner = part.get("reviewer_id", f"R{i}")
        raw_rating, rating = read_score(part, body, "rating", rating_spec, owner)
        raw_confidence, confidence = read_score(
            part, body, "confidence", confidence_spec, owner
        )
        leverage: Literal["low", "medium", "high"] = "medium"
        if rating is not None:
            if rating_spec.is_borderline(rating):
                leverage = "high"
            elif (
                (
                    rating <= 2
                    if scale in (5, 10)
                    else rating_spec.position(rating) <= 0.2
                )
                and confidence is not None
                and confidence_spec.position(confidence) <= 0.25
            ):
                leverage = "low"
        profiles.append(
            ReviewerProfile(
                reviewer_id=owner,
                source_note_id=part.get("source_note_id"),
                rating=rating,
                confidence=confidence,
                raw_rating=raw_rating,
                raw_confidence=raw_confidence,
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
        scales=scales,
        forum_id=forum,
        source=path.name,
        fetched_at=datetime.now(UTC),
        reviewers=tuple(profiles),
    )
