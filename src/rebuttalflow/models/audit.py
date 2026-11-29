from typing import Annotated, Literal

from pydantic import BaseModel, Field

Text = Annotated[str, Field(pattern=r"\S")]


class Critique(BaseModel, extra="forbid"):
    block_id: Text
    version: int = Field(ge=1)
    content_hash: str = Field(pattern="^sha256:[0-9a-f]{64}$")
    pdf_hash: str | None = Field(pattern="^sha256:[0-9a-f]{64}$")
    verdict: Literal["accept", "revise"]
    coverage: Text
    evidence: Text
    tone_and_limits: Text
    feedback: Text


class CriticRecord(Critique):
    dispatch_id: str = Field(pattern=r"^dispatch_[0-9a-f]{32}$")
    snapshot_id: Text
    context_hash: str = Field(pattern="^sha256:[0-9a-f]{64}$")


class Finding(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    rule: str
    level: Literal["PASS", "WARN", "FAIL"]
    target: str
    message: str


class AuditReport(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    findings: list[Finding]
    critic_reviews: list[CriticRecord] = Field(default_factory=list)

    @property
    def passed(self) -> bool:
        return bool(self.findings) and all(f.level != "FAIL" for f in self.findings)
