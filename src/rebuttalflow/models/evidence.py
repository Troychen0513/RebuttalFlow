from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, Field, JsonValue, model_validator

Text = Annotated[str, Field(pattern=r"\S")]


class EvidenceStatus(StrEnum):
    RAW = "raw"
    VALIDATING = "validating"
    VALIDATED = "validated"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class ExternalResultSource(BaseModel, extra="forbid"):
    claim_impacts: dict[
        Text, Literal["supports", "weakens", "refutes", "inconclusive"]
    ] = Field(default_factory=dict)
    source_path: Text
    file_sha256: str = Field(pattern="^sha256:[0-9a-f]{64}$")
    imported_by: Text
    imported_at: AwareDatetime
    environment_note: Text | None = None
    linked_issue_ids: list[Text] = Field(min_length=1)


class Evidence(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    evidence_id: Text
    provenance_kind: Literal[
        "local_controlled", "external_import", "manuscript_existing"
    ] = "local_controlled"
    external_source: ExternalResultSource | None = None
    source_run_ids: list[Text] = Field(default_factory=list)
    task_id: Text | None = None
    protocol_hash: str | None = Field(default=None, pattern="^sha256:[0-9a-f]{64}$")
    claim_ids: list[Text] = Field(default_factory=list)
    issue_ids: list[Text] = Field(default_factory=list)
    metrics: dict[str, JsonValue]
    validation_status: EvidenceStatus = EvidenceStatus.RAW
    validation_report: dict[str, JsonValue] = Field(default_factory=dict)
    artifact_paths: list[Text] = Field(default_factory=list)
    human_verified: bool = False

    @model_validator(mode="after")
    def provenance(self) -> Self:
        if self.provenance_kind == "local_controlled":
            if (
                self.external_source
                or not self.source_run_ids
                or not self.task_id
                or not self.protocol_hash
            ):
                raise ValueError(
                    "Controlled evidence requires runs, task and locked protocol"
                )
        elif (
            not self.external_source
            or self.source_run_ids
            or self.task_id is not None
            or self.protocol_hash is not None
            or self.external_source.linked_issue_ids != self.issue_ids
        ):
            raise ValueError(
                "External evidence requires source metadata, matching issues and no controlled run binding"
            )
        return self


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
