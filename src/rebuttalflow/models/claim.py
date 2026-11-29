from typing import Annotated, Literal

from pydantic import BaseModel, Field

Text = Annotated[str, Field(pattern=r"\S")]


class Claim(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    claim_id: Text
    statement: Text
    paper_location: Text
    claim_type: Literal["empirical", "theoretical", "methodological"]
    supporting_evidence_ids: list[Text] = Field(default_factory=list)
    contradicting_evidence_ids: list[Text] = Field(default_factory=list)
    confidence_status: Text
    unverified_assumptions: list[Text] = Field(default_factory=list)
