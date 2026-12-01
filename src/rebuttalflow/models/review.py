from datetime import datetime
from typing import Literal

from pydantic import Field

from rebuttalflow.models.workspace import Key, Record


class ReviewerProfile(Record, frozen=True):
    reviewer_id: Key
    rating: float | None = None
    confidence: float | None = None
    summary: str | None = None
    flip_leverage: Literal["high", "medium", "low"] = "medium"
    raw_text: str = Field(min_length=1)
    note_hash: str


class ReviewSnapshot(Record, frozen=True):
    fetched_at: datetime
    source: str
    reviewers: tuple[ReviewerProfile, ...]
