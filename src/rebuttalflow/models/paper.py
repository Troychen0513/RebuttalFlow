from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field


class Label(BaseModel, extra="forbid"):
    kind: Literal["section", "table", "figure", "equation", "other"]
    number: str


class PaperBuild(BaseModel, extra="forbid"):
    version: int = Field(ge=1)
    build_id: str = Field(pattern="^build_[0-9a-f]{32}$")
    paper_git_commit: str
    pdf_sha256: str | None = Field(pattern="^sha256:[0-9a-f]{64}$")
    compiled_at: AwareDatetime
    succeeded: bool
    aux_labels_index: dict[str, Label]
    diagnostics: list[str]
    revision_highlights: bool
    diff_base: str | None = None
