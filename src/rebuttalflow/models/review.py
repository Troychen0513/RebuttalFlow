from datetime import UTC
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, Field

Text = Annotated[str, Field(pattern=r"\S")]


class ReviewSnapshot(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    snapshot_id: Text
    fetched_at: Annotated[AwareDatetime, AfterValidator(lambda t: t.astimezone(UTC))]
    forum_id: Text
    source: Text
    note_hashes: dict[str, str]
