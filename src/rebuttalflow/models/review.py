from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from rebuttalflow.models.workspace import Key, Record, ReviewScales


class ReviewerProfile(Record, frozen=True):
    reviewer_id: Key
    source_note_id: Key | None = None
    rating: float | None = None
    confidence: float | None = None
    raw_rating: str | None = None
    raw_confidence: str | None = None
    summary: str | None = None
    flip_leverage: Literal["high", "medium", "low"] = "medium"
    raw_text: str = Field(min_length=1)
    note_hash: str


class ReviewSnapshot(Record, frozen=True):
    forum_id: Key | None = None
    scales: ReviewScales | None = None
    fetched_at: datetime
    source: str
    reviewers: tuple[ReviewerProfile, ...]

    def snapshot_json(self) -> str:
        # Offline feedback packs use the digest of these exact bytes as their identity.
        exclude: dict[str, Any] = {}
        if "scales" not in self.model_fields_set:
            exclude = {
                "scales": True,
                "forum_id": True,
                "reviewers": {
                    "__all__": {"raw_rating", "raw_confidence", "source_note_id"}
                },
            }
        return self.model_dump_json(indent=2, exclude=exclude) + "\n"


class FollowUp(Record, frozen=True):
    note_id: Key
    reviewer_id: Key
    raw_text: str = Field(min_length=1)
    note_hash: str
    added_at: datetime
