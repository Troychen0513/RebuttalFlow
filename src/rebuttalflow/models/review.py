from datetime import datetime
from typing import Literal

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


class FollowUp(Record, frozen=True):
    note_id: Key
    reviewer_id: Key
    raw_text: str = Field(min_length=1)
    note_hash: str
    added_at: datetime
