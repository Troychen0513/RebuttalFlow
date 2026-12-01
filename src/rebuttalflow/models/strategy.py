from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field

Text = Annotated[str, Field(pattern=r"\S")]
Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")]


class HumanDecision(BaseModel, extra="forbid"):
    actor: str = Field(pattern=r"^human:\s*\S.*$")
    decided_at: AwareDatetime
    reason: Text


class StrategyAction(BaseModel, extra="forbid"):
    action_type: Text
    description: Text
    requires_task: bool = False
    estimated_cost: Text | None = None
    risk: Text | None = None


class ResponseStrategy(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    strategy_id: Id
    issue_ids: list[Text] = Field(min_length=1)
    cluster_id: Text | None = None
    strategy_type: Literal[
        "clarification", "writing", "analysis", "experiment", "limitation", "mixed"
    ]
    rationale: Text
    existing_evidence_refs: list[Text] = Field(default_factory=list)
    required_actions: list[StrategyAction] = Field(default_factory=list)
    linked_task_ids: list[Text] = Field(default_factory=list)
    expected_outcome: Text
    risks_or_caveats: list[Text] = Field(default_factory=list)
    status: Literal[
        "proposed",
        "confirmed",
        "in_progress",
        "needs_revision",
        "completed",
        "superseded",
        "rejected",
    ] = "proposed"
    supersedes_strategy_id: Text | None = None
    human_decision: HumanDecision | None = None
    version: int = Field(default=1, ge=1, strict=True)
