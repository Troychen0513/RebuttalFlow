"""A complete local review document: optional '# R1' or '## Reviewer 2' headings."""

import re
from pathlib import Path

from rebuttalflow.controller.reviews import invalid
from rebuttalflow.models.review import ReviewData


class TextReviews:
    name = "local-text"
    network = False

    def __init__(self, path: Path):
        self.path = path

    def fetch(self, forum_id: str | None) -> ReviewData:
        if self.path.suffix.lower() not in {".txt", ".md", ".markdown"}:
            raise invalid("file", "Expected a Markdown or text file")
        try:
            raw = self.path.read_bytes().decode("utf-8-sig")
        except UnicodeError as exc:
            raise invalid("file", "Expected UTF-8 text") from exc
        heads = list(
            re.finditer(r"(?im)^#{1,6}[ \t]+(?:R|Reviewer[ \t]+)(\d+)[ \t]*\r?$", raw)
        )
        parts = [
            (
                f"R{h[1]}",
                raw[h.end() : heads[n + 1].start() if n + 1 < len(heads) else None],
            )
            for n, h in enumerate(heads)
        ] or [("R1", raw)]
        if any(not body.strip() for _, body in parts) or len(dict(parts)) != len(parts):
            raise invalid("reviews", "Empty or duplicate reviewer section")
        return ReviewData(
            forum={"id": forum_id or "local-paper", "source_text": raw},
            reviews=[
                {"id": "local-" + r, "signatures": [r], "content": {"review": body}}
                for r, body in parts
            ],
            discussion=[],
            invitations=[],
        )
