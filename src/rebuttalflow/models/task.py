from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

Text = Annotated[str, Field(pattern=r"\S")]
TaskType = Literal[
    "empirical", "writing", "theory", "clarification", "reproduction", "data_check"
]


class TaskStatus(StrEnum):
    DRAFT = "draft"
    VALIDATED = "validated"
    PROTOCOL_LOCKED = "protocol_locked"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    ABORTED = "aborted"
    NEEDS_HUMAN_REVIEW = "needs_human_review"


class Section(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"


class CodeSpec(Section):
    repository: Text
    base_commit: Text
    entrypoint: Text
    allowed_edit_paths: list[Text]


class Dataset(Section):
    name: Text
    version: Text | None = None
    checksum: Text | None = None

    @model_validator(mode="after")
    def identified(self) -> Self:
        if not (self.version or self.checksum):
            raise ValueError("set dataset.version or dataset.checksum")
        return self


class ProtocolSpec(Section):
    dataset: Dataset
    baselines: list[Text]
    variables: list[Text]
    fixed_variables: list[Text]
    metrics: list[Text]
    seeds: list[int]


class BudgetSpec(Section):
    max_gpu_hours: float = Field(ge=0, allow_inf_nan=False)
    max_wall_time_minutes: float = Field(gt=0, allow_inf_nan=False)
    max_retries: int = Field(ge=0)
    max_gpu_memory_gb: float = Field(ge=0, allow_inf_nan=False)
    gpu_count: int = Field(default=0, ge=0)


class TaskApprovalPolicy(Section):
    required_before_protocol_lock: bool = True
    required_for_protocol_change: bool = True


class TaskSpec(Section):
    task_id: str = Field(pattern="^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")
    title: Text
    task_type: TaskType
    linked_issue_ids: list[Text] = Field(min_length=1)
    objective: Text
    hypothesis: Text | None = None
    protocol_version: int = Field(default=1, ge=1)
    protocol_hash: str | None = Field(default=None, pattern="^sha256:[0-9a-f]{64}$")
    code: CodeSpec
    protocol: ProtocolSpec | None = None
    budget: BudgetSpec
    acceptance_criteria: list[Text] = Field(min_length=1)
    human_approval: TaskApprovalPolicy = Field(default_factory=TaskApprovalPolicy)
    worktree_path: Text | None = None
    status: TaskStatus = TaskStatus.DRAFT

    @model_validator(mode="after")
    def empirical_hypothesis(self) -> Self:
        if self.task_type == "empirical" and self.hypothesis is None:
            raise ValueError("set hypothesis for an empirical task")
        return self
