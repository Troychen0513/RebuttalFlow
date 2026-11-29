from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, JsonValue

Text = Annotated[str, Field(pattern=r"\S")]


class EvidenceStatus(StrEnum):
    RAW = "raw"
    VALIDATING = "validating"
    VALIDATED = "validated"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class Evidence(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    evidence_id: Text
    source_run_ids: list[Text] = Field(min_length=1)
    task_id: Text
    protocol_hash: str = Field(pattern="^sha256:[0-9a-f]{64}$")
    claim_ids: list[Text] = Field(default_factory=list)
    issue_ids: list[Text] = Field(default_factory=list)
    metrics: dict[str, JsonValue]
    validation_status: EvidenceStatus = EvidenceStatus.RAW
    validation_report: dict[str, JsonValue] = Field(default_factory=dict)
    artifact_paths: list[Text] = Field(default_factory=list)
    human_verified: bool = False


class Observation(BaseModel, extra="forbid"):
    baseline: Text
    variable: Text
    seed: int = Field(strict=True)
    precision: Text
    fixed_variables: list[Text]
    protocol_deviation: str | None
    metrics: dict[Text, Annotated[float, Field(strict=True, allow_inf_nan=False)]]


class Measurements(BaseModel, extra="forbid"):
    observations: list[Observation] = Field(min_length=1)


class EvidenceRecord(Evidence):
    evidence_id: str = Field(pattern="^E[0-9]{3,}$")
    version: int = Field(default=1, ge=1)
    interpretation: str
    markdown_table: str
    latex_table: str
