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


class Note(BaseModel, extra="forbid"):
    forum: Text
    replyto: Text
    readers: list[Text]
    writers: list[Text]
    signatures: list[Text]
    content: dict[str, dict[Literal["value"], str]]


class NoteEdit(BaseModel, extra="forbid"):
    invitation: Text
    signatures: list[Text]
    note: Note


class Ticket(ApprovalRecord):
    dry_run_only: bool = False
    approval_id: str = Field(pattern=r"^approval_[0-9a-f]{32}$")
    target_reviewer: Text
    draft_version: int = Field(ge=1)
    payload: NoteEdit
    status: Literal["ready", "invalidated", "reserved", "uncertain", "submitted"] = (
        "ready"
    )
    reserved_at: Timestamp | None = None
    submitted_at: Timestamp | None = None

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if (
            len(self.response_block_ids) != 1
            or not self.approved_by.startswith("human:")
            or not self.approved_by[6:].strip()
            or self.used != (self.status == "submitted")
            or self.used != bool(self.published_note_id)
            or self.used != bool(self.submitted_at)
            or self.target_forum != self.payload.note.forum
            or (
                self.reserved_at is not None
                and not self.approved_at <= self.reserved_at < self.expires_at
            )
            or (self.used and self.used_at != self.reserved_at)
            or bool(self.reserved_at)
            != (self.status in {"reserved", "uncertain", "submitted"})
        ):
            raise ValueError("inconsistent approval identity, reservation or receipt")
        return self
