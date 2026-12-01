from typing import Annotated, Literal

from pydantic import BaseModel, Field

Text = Annotated[str, Field(pattern=r"\S")]


class ResponseLinks(BaseModel, extra="forbid"):
    strategy_ids: list[Text] = Field(default_factory=list)
    manuscript_change_ids: list[Text] = Field(default_factory=list)
    disposition_summary: dict[Text, Text] = Field(default_factory=dict)


class ResponseBlock(ResponseLinks):
    schema_version: Literal["1.0"] = "1.0"
    block_id: Text
    target_reviewer: Text
    issue_ids: list[Text] = Field(min_length=1)
    draft_path: Text
    version: int = Field(ge=1)
    evidence_ids: list[Text] = Field(default_factory=list)
    paper_edit_locations: list[Text] = Field(default_factory=list)
    critic_report_path: Text | None = None
    audit_passed: bool = False
    approval_id: Text | None = None
    pdf_hash: str | None = Field(default=None, pattern="^sha256:[0-9a-f]{64}$")
    claim_ids: list[Text] = Field(default_factory=list)
    no_evidence_reason: Text | None = None


class DraftInput(ResponseLinks):
    schema_version: Literal["1.0"] = "1.0"
    block_id: Text
    target_reviewer: Text
    issue_ids: list[Text] = Field(min_length=1)
    issue_versions: dict[Text, Annotated[int, Field(ge=1, strict=True)]]
    evidence_ids: list[Text] = Field(default_factory=list)
    paper_edit_locations: list[Text] = Field(default_factory=list)
    text: Text
    pdf_hash: str | None = Field(default=None, pattern="^sha256:[0-9a-f]{64}$")
    claim_ids: list[Text] = Field(default_factory=list)
    no_evidence_reason: Text | None = None


class RegisteredDraft(ResponseBlock):
    text: Text
