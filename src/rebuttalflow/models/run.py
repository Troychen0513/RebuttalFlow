from datetime import UTC
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    Field,
    JsonValue,
    model_validator,
)

Text = Annotated[str, Field(pattern=r"\S")]
Timestamp = Annotated[AwareDatetime, AfterValidator(lambda t: t.astimezone(UTC))]


class RunStatus(StrEnum):
    CREATED = "created"
    PREPARING = "preparing"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    ABORTED = "aborted"
    NEEDS_HUMAN_REVIEW = "needs_human_review"


class Gpu(BaseModel, extra="forbid"):
    id: int = Field(ge=0)
    model: Text
    free_gb: float = Field(ge=0, allow_inf_nan=False)
    driver: str | None = None


class EnvInfo(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    python: Text
    cuda: Text | None = None
    driver: Text | None = None
    dependencies: dict[str, str] = Field(default_factory=dict)


class RunManifest(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    run_id: str = Field(pattern="^run_[0-9]{8}_[0-9]{6}_[0-9a-f]+$")
    task_id: Text
    protocol_version: int = Field(ge=1)
    protocol_hash: str = Field(pattern="^sha256:[0-9a-f]{64}$")
    git_commit: Text
    worktree_dirty: bool
    code_patch_sha256: str | None = Field(default=None, pattern="^sha256:[0-9a-f]{64}$")
    dataset_checksum: Text | None = None
    config_checksum: Text | None = None
    command: list[str] = Field(min_length=1)
    environment: EnvInfo
    gpu_allocation: list[dict[str, JsonValue]] = Field(default_factory=list)
    seed: int | None = None
    started_at: Timestamp
    finished_at: Timestamp | None = None
    exit_code: int | None = None
    status: RunStatus = RunStatus.CREATED
    auto_repair_record: dict[str, JsonValue] | None = None
    metrics_path: Text | None = None
    metrics_sha256: str | None = Field(default=None, pattern="^sha256:[0-9a-f]{64}$")
    failure_reason: str | None = None
    gpu_hours: float = Field(default=0, ge=0, allow_inf_nan=False)
    reserved_seconds: float = Field(default=0, ge=0, allow_inf_nan=False)
    notices: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def ordered_times(self) -> Self:
        if self.finished_at is not None and self.finished_at < self.started_at:
            raise ValueError("finished_at must be at or after started_at")
        return self
