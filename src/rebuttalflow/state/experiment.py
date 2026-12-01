"""Replayable experiment transactions. Runtime leases are not snapshots."""

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, Field, JsonValue

from rebuttalflow.models.dispatch import AgentDispatchRecord
from rebuttalflow.models.events import StateEvent
from rebuttalflow.models.run import RunManifest, RunStatus
from rebuttalflow.models.task import TaskSpec, TaskStatus
from rebuttalflow.state.errors import StateError
from rebuttalflow.state.machines import check_run, check_task


def protocol_hash(t: TaskSpec) -> str:
    fields = set(TaskSpec.model_fields) - {
        "status",
        "title",
        "worktree_path",
        "protocol_hash",
    }
    encoded = json.dumps(
        t.model_dump(mode="json", include=fields),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def human(actor: str) -> None:
    if not (actor.startswith("human:") and actor[6:].strip()):
        raise StateError(
            "human_required",
            "actor",
            "Confirmation requires a named human",
            "Use human:<name> after reviewing the proposal.",
            5,
        )


class TaskRecord(TaskSpec):
    version: int = Field(ge=1)
    retries: int = Field(default=0, ge=0)
    queue_position: int | None = None
    stop_requested: bool = False
    pending_repair: dict[str, JsonValue] | None = None
    changelog: list[str] = Field(default_factory=list)

    def spec(self) -> TaskSpec:
        return TaskSpec.model_validate(
            self.model_dump(include=set(TaskSpec.model_fields))
        )

    def file_spec(self) -> TaskSpec:
        spec = self.spec()
        if self.protocol_hash:
            return spec.model_copy(
                update={"status": TaskStatus.PROTOCOL_LOCKED, "worktree_path": None}
            )
        return spec


class ExperimentChange(BaseModel, extra="forbid"):
    operation: Literal[
        "create",
        "edit",
        "validate",
        "approve",
        "revise",
        "dispatch",
        "guard",
        "queue",
        "start",
        "finish",
        "stop",
        "repair",
        "reclaim",
    ]
    task: TaskRecord
    run: RunManifest | None = None
    dispatch: AgentDispatchRecord | None = None
    reclaimed: list[str] = Field(default_factory=list)

    def action(
        self, old: TaskRecord | None
    ) -> Literal["create", "state_transition", "protocol_lock", "update"]:
        if self.operation == "create":
            return "create"
        if self.operation == "approve":
            return "protocol_lock"
        return (
            "state_transition" if old and old.status != self.task.status else "update"
        )

    def verify(
        self, event: StateEvent, old: TaskRecord | None, runs: dict[str, RunManifest]
    ) -> None:
        t = self.task
        if self.operation == "approve":
            human(event.actor)
        if t.protocol_hash and t.protocol_hash != protocol_hash(t):
            raise ValueError("task fields no longer match sealed protocol")
        if (
            old
            and old.protocol_hash
            and self.operation != "revise"
            and t.protocol_hash != old.protocol_hash
        ):
            raise ValueError("cannot replace or unlock an approved protocol")
        if (self.run is not None) != (self.operation in {"start", "finish"}) or (
            self.dispatch is not None
        ) != (self.operation == "dispatch"):
            raise ValueError("experiment operation does not match payload")
        if (
            event.entity_id != t.task_id
            or event.action != self.action(old)
            or event.old_state != (old.status if old else None)
            or event.new_state != t.status
            or t.version != (old.version + 1 if old else 1)
        ):
            raise ValueError("inconsistent task or version in experiment event")
        if old is None:
            if self.operation != "create" or t.status != TaskStatus.DRAFT:
                raise ValueError("expected new draft task")
        elif t.status != old.status:
            last = next(
                (r for r in reversed(runs.values()) if r.task_id == t.task_id), None
            )
            check_task(
                old,
                t.status,
                approval_recorded=self.operation == "approve",
                locked_hash=t.protocol_hash,
                retries_used=old.retries - 1 if old.pending_repair else None,
                engineering_error=bool(
                    last and last.failure_reason == "engineering_error"
                ),
                requires_review=t.status == TaskStatus.NEEDS_HUMAN_REVIEW,
                cancelled=self.operation == "stop",
                next_protocol_version=t.protocol_version,
            )
        if self.run:
            r = self.run
            if (r.task_id, r.protocol_version, r.protocol_hash) != (
                t.task_id,
                t.protocol_version,
                t.protocol_hash,
            ):
                raise ValueError("run does not match locked task")
            previous = runs.get(r.run_id)
            if previous:
                check_run(previous.status, r.status)
            else:
                check_run(RunStatus.CREATED, RunStatus.PREPARING)
                check_run(RunStatus.PREPARING, r.status)
        if self.dispatch and self.dispatch.target_entity_id != t.task_id:
            raise ValueError("dispatch does not match task")
