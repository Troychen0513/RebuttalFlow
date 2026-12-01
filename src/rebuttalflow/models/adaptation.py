from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field

Text = Annotated[str, Field(pattern=r"\S")]
Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")]


class HumanDecision(BaseModel, extra="forbid"):
    actor: str = Field(pattern=r"^human:\s*\S.*$")
    decided_at: AwareDatetime
    reason: Text


Trigger = Literal[
    "evidence", "claim", "strategy", "manuscript_change", "review_snapshot"
]
ImpactType = Literal[
    "issue",
    "cluster",
    "strategy",
    "claim",
    "manuscript_change",
    "response_block",
    "audit",
    "approval",
]
Reason = Literal[
    "direct_evidence_link",
    "shared_task_issue",
    "shared_cluster_issue",
    "claim_status_changed",
    "strategy_superseded",
    "manuscript_changed",
    "cross_reviewer_drift",
]
Action = Literal[
    "reevaluate_strategy",
    "update_claim",
    "revise_manuscript",
    "revise_draft",
    "rerun_audit",
    "reapprove",
]


class ImpactedItem(BaseModel, extra="forbid"):
    entity_type: ImpactType
    entity_id: Text
    reviewer: Text | None = None
    reason: Reason
    action_required: Action


class ImpactAnalysisReport(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    impact_id: Text
    trigger_entity_type: Trigger
    trigger_entity_id: Text
    affected_reviewers: list[Text]
    impacted_items: list[ImpactedItem]
    potential_conflicts: list[Text] = Field(default_factory=list)
    computed_at: AwareDatetime


class StrategyReevaluation(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    reevaluation_id: Id
    strategy_id: Text
    strategy_version: int = Field(ge=1, strict=True)
    trigger_evidence_ids: list[Text] = Field(min_length=1)
    impact_id: Text
    claim_impacts: dict[Text, Literal["supports", "weakens", "refutes", "inconclusive"]]
    verdict: Literal[
        "still_valid",
        "needs_additional_task",
        "needs_strategy_pivot",
        "blocked_needs_human",
    ]
    rationale: Text
    proposed_strategy_id: Text | None = None
    proposed_task_ids: list[Text] = Field(default_factory=list)
    status: Literal["proposed", "confirmed", "rejected"] = "proposed"
    human_decision: HumanDecision | None = None
    version: int = Field(default=1, ge=1, strict=True)


StaleReason = Literal[
    "review_updated",
    "protocol_superseded",
    "evidence_changed",
    "cross_reviewer_drift",
    "strategy_superseded",
    "manuscript_changed",
    "draft_modified",
]


class StaleItem(BaseModel, extra="forbid"):
    entity_type: Text
    entity_id: Text
    reason: StaleReason
    source_id: Text


class StalenessReport(BaseModel, extra="forbid"):
    items: list[StaleItem]
    pending_decisions: dict[str, list[str]] = Field(default_factory=dict)
