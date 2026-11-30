"""Standalone audit inputs: reported results, not registered research evidence."""

from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

Text = Annotated[str, Field(pattern=r"\S")]
ID = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")]
Number = Annotated[Decimal, Field(allow_inf_nan=False)]
Comparison = Literal["<", "<=", "==", "!=", ">=", ">"]
Verdict = Literal["supported", "contradicted", "insufficient"]


class StrictModel(BaseModel, extra="forbid"):
    pass


class AuditFile(StrictModel):
    schema_version: Literal["1.0"] = "1.0"


class Excerpt(StrictModel):
    id: ID
    excerpt: Text
    source: Text | None = None


class ReviewExcerpts(AuditFile):
    reviews: list[Excerpt] = Field(min_length=1)


class ResultTable(StrictModel):
    id: ID
    source: Text
    scope: Text
    metric: Text
    unit: Text
    conditions: dict[Text, dict[Text, Number]] = Field(min_length=1)


class ExistingResults(AuditFile):
    results: list[ResultTable]


class EvidenceCheck(StrictModel):
    result: ID
    condition: Text | None = None
    method: Text
    op: Comparison
    baseline: Text | None = None
    value: Number | None = None

    @model_validator(mode="after")
    def one_reference(self) -> Self:
        if (self.baseline is None) == (self.value is None):
            raise ValueError("Supply exactly one of baseline or value")
        if self.method == self.baseline:
            raise ValueError("The method and baseline must differ")
        return self


class DraftClaim(StrictModel):
    id: ID
    quote: Text
    review_ids: list[ID] = Field(min_length=1)
    checks: list[EvidenceCheck] = Field(default_factory=list)


class AnnotatedDraft(AuditFile):
    text: Text
    claims: list[DraftClaim] = Field(min_length=1)


class CheckRow(StrictModel):
    check: EvidenceCheck
    condition: str | None = None
    source: str | None = None
    scope: str | None = None
    metric: str | None = None
    unit: str | None = None
    observed: Decimal | None = None
    reference: Decimal | None = None
    verdict: Verdict
    reason: str | None = None


class ClaimRow(StrictModel):
    id: str
    quote: str
    review_ids: list[str]
    verdict: Verdict
    checks: list[CheckRow]


class ReviewRow(Excerpt):
    claim_ids: list[str]


class EvidenceAuditReport(AuditFile):
    passed: bool
    limitations: str
    input_sha256: dict[str, str]
    claims: list[ClaimRow]
    reviews: list[ReviewRow]
