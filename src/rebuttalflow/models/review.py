from datetime import UTC
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, Field

Text = Annotated[str, Field(pattern=r"\S")]


class ReviewSnapshot(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    snapshot_id: Text
    fetched_at: Annotated[AwareDatetime, AfterValidator(lambda t: t.astimezone(UTC))]
    forum_id: Text
    source: Text
    note_hashes: dict[str, str]


class ReviewData(BaseModel, extra="forbid"):
    """Complete, unmodified JSON objects from one forum, partitioned by role."""

    schema_version: Literal["1.0"] = "1.0"
    forum: dict[str, Any]
    reviews: list[dict[str, Any]]
    discussion: list[dict[str, Any]]
    invitations: list[dict[str, Any]]


class ArchiveEntry(ReviewSnapshot):
    snapshot_id: str = Field(pattern=r"^snapshot_[0-9]{8}_[0-9]{6}(_[0-9a-f]{8})?$")
    raw_hash: str
    rules_hash: str
    reviewers: dict[str, str]
    suggested_limit: int | None = Field(default=None, gt=0)
