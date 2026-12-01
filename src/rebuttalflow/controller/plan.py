"""One log append for a quote-checked multi-entity agent proposal."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

from rebuttalflow.controller.experiment_files import project_files
from rebuttalflow.controller.project import Project
from rebuttalflow.controller.reviews import Reviews, invalid
from rebuttalflow.models.cluster import IssueCluster
from rebuttalflow.models.events import StateEvent
from rebuttalflow.models.issue import TriageItem, TriageProposal
from rebuttalflow.models.strategy import ResponseStrategy
from rebuttalflow.models.task import TaskSpec
from rebuttalflow.state.snapshot import apply_plan


class Proposal(BaseModel, extra="forbid"):
    snapshot_id: str | None = None
    issues: list[TriageItem] = Field(default_factory=list)
    clusters: list[IssueCluster] = Field(default_factory=list)
    strategies: list[ResponseStrategy] = Field(default_factory=list)
    tasks: list[TaskSpec] = Field(default_factory=list)


def propose_plan(
    p: Project, batch: Proposal, *, dry_run: bool = False
) -> dict[str, Any]:
    with p.session(write=True, dry_run=dry_run) as s:
        data = batch.model_dump(mode="json", exclude={"snapshot_id"})
        if not any(data.values()):
            raise invalid("plan", "Empty plan proposal")
        if batch.issues:
            if not batch.snapshot_id:
                raise invalid("snapshot_id", "Pin the snapshot containing these quotes")
            rows = Reviews(p).triage_records(
                s, TriageProposal(snapshot_id=batch.snapshot_id, issues=batch.issues)
            )
            data["issues"] = [i.model_dump(mode="json") for i in rows.values()]
        e = StateEvent(
            entity_id="workspace",
            entity_type="plan",
            event_id="evt_" + uuid4().hex,
            action="update",
            old_state=None,
            new_state="propose",
            actor="agent:planner",
            timestamp=datetime.now(UTC),
            reason="Propose reviewed workspace plan",
            payload=data,
        )
        apply_plan(s, e)
        if not dry_run:
            p.persist_plan(s, e)
            for task in batch.tasks:
                from rebuttalflow.state.experiment import ExperimentChange

                project_files(
                    p.workspace,
                    s,
                    ExperimentChange(
                        operation="create", task=s.tasks.items[task.task_id]
                    ),
                )
        return {
            "proposed": {k: len(v) for k, v in data.items()},
            "event_id": e.event_id,
        }
