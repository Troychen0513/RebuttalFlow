from datetime import UTC
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, AwareDatetime, BaseModel, Field, model_validator

Text = Annotated[str, Field(pattern=r"\S")]
Digest = Annotated[str, Field(pattern="^sha256:[0-9a-f]{64}$")]
Timestamp = Annotated[AwareDatetime, AfterValidator(lambda t: t.astimezone(UTC))]


class ApprovalRecord(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    approval_id: Text
    target_forum: Text
    target_note_type: Text
    response_block_ids: list[Text] = Field(default_factory=list)
    content_hash: Digest
    pdf_hash: Digest | None = None
    approved_by: Text
    approved_at: Timestamp
    expires_at: Timestamp
    used: bool = False
    used_at: Timestamp | None = None
    published_note_id: Text | None = None

    @model_validator(mode="after")
    def check_window(self) -> Self:
        if self.expires_at <= self.approved_at:
            raise ValueError("expires_at must be after approved_at")
        if self.used != (self.used_at is not None):
            raise ValueError("set used_at exactly when used is true")
        if self.used_at and not self.approved_at <= self.used_at < self.expires_at:
            raise ValueError("used_at must fall inside the approval window")
        return self
