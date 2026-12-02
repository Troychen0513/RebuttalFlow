"""Import local Markdown or JSON. Review content is data, not instructions."""

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from markdown_it import MarkdownIt

from rebuttalflow.models.review import ReviewerProfile, ReviewSnapshot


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


def number(value: object) -> float | None:
    match = re.match(r"\s*(\d+(?:\.\d+)?)", str(value))
    return float(match[1]) if match else None


def import_reviews(path: Path, scale: int = 10) -> ReviewSnapshot:
    raw = path.read_bytes().decode("utf-8-sig")
    parts: list[dict[str, Any]]
    if path.suffix.lower() == ".json":
        data = json.loads(raw)
        parts = data.get("reviews", []) if isinstance(data, dict) else data
        if not isinstance(parts, list) or not all(isinstance(r, dict) for r in parts):
            raise ValueError("Expected a JSON list of reviewers")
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
