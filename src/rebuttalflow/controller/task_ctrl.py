from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import yaml
from pydantic import ValidationError

from rebuttalflow.controller.artifacts import workspace_file
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.reviews import check_version
from rebuttalflow.models.dispatch import AgentDispatchRecord
from rebuttalflow.models.run import RunManifest
from rebuttalflow.models.task import TaskSpec, TaskStatus
from rebuttalflow.state.errors import invalid_schema
from rebuttalflow.state.experiment import (
    ExperimentChange,
    TaskRecord,
    human,
    protocol_hash,
)
from rebuttalflow.state.locking import locked
from rebuttalflow.state.snapshot import Projection

__all__ = ["Intent", "TaskRecord", "Tasks", "load_spec", "problem", "protocol_hash"]


def problem(field: str, message: str, code: int = 3) -> StateError:
    return StateError(
        "experiment_blocked",
        field,
        message,
        "Inspect task show, configuration and archived diagnostics before retrying.",
        code,
    )


def load_spec(path: Path) -> TaskSpec:
    try:
        return TaskSpec.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except ValidationError as exc:
        raise invalid_schema(exc, "task_spec") from exc
    except (ValueError, OSError, yaml.YAMLError) as exc:
        raise problem("task_spec", str(exc), 2) from exc


@dataclass(frozen=True)
class Intent:
    actor: str
    reason: str
    dry: bool = False
    strategy_id: str | None = None

    def check_strategy(self, s: Projection, spec: TaskSpec) -> None:
        if self.strategy_id is None:
            return
        strategy = s.strategies.items.get(self.strategy_id)
        if (
            not strategy
            or strategy.status not in {"confirmed", "in_progress"}
            or set(spec.linked_issue_ids) != set(strategy.issue_ids)
        ):
            raise problem(
                "strategy_id", "Link all issues of one active confirmed strategy"
            )

    def __post_init__(self) -> None:
        if not self.actor.strip() or not self.reason.strip():
            raise problem("actor/reason", "Nonblank actor and reason required", 2)


class Tasks:
    def __init__(self, project: Project):
        self.project = project
        self.ws = project.workspace

    def path(self, relative: str) -> Path:
        return workspace_file(self.ws, relative)

    def get(
        self, key: str, version: int | None = None, *, dry: bool = False
    ) -> TaskRecord:
        with self.project.session(dry_run=dry) as state:
            t = state.tasks.items.get(key)
            if not t:
                raise problem("task_id", f"Unknown task: {key}", 2)
            if version is not None:
                check_version(t.version, version, key)
            return t

    @contextmanager
    def worker(self, t: TaskRecord, *, dry: bool) -> Iterator[None]:
        if dry:
            yield
        else:
            with locked(self.path(f"state/task_{t.task_id}.lock"), 0):
                yield

    def create(
        self,
        issue: str,
        spec: TaskSpec | None,
        intent: Intent,
        *,
        linked: list[str] | None = None,
    ) -> TaskRecord:
        with self.project.session(write=True, dry_run=intent.dry) as s:
            if spec is None:
                source = s.get_issue(issue)
                key = "T" + uuid4().hex[:12]
                spec = TaskSpec.model_validate(
                    {
                        "task_id": key,
                        "title": source.summary,
                        "linked_issue_ids": linked or [issue],
                        "task_type": "empirical",
                        "objective": source.concern,
                        "hypothesis": "TODO",
                        "code": {
                            "repository": ".",
                            "base_commit": "HEAD",
                            "entrypoint": f"experiments/{key}.py",
                            "allowed_edit_paths": [f"experiments/{key}.py"],
                        },
                        "budget": {
                            "max_gpu_hours": 0,
                            "max_wall_time_minutes": 1,
                            "max_retries": 0,
                            "max_gpu_memory_gb": 0,
                        },
                        "acceptance_criteria": ["TODO"],
                    }
                )
            intent.check_strategy(s, spec)
            for key in {*spec.linked_issue_ids, issue}:
                s.get_issue(key)
            if (
                issue not in spec.linked_issue_ids
                or spec.task_id in s.tasks.items
                or spec.status != TaskStatus.DRAFT
                or spec.protocol_hash
                or spec.worktree_path
                or spec.protocol_version != 1
            ):
                raise problem(
                    "task_spec", "Expected a new, linked, unlocked version 1 draft"
                )
            t = TaskRecord(**spec.model_dump(), version=1)
            self.project.experiment(
                s,
                ExperimentChange(operation="create", task=t),
                intent.actor,
                intent.reason,
                dry_run=intent.dry,
            )
            return t

    def change(
        self,
        old: TaskRecord,
        op: str,
        intent: Intent,
        *,
        spec: TaskSpec | None = None,
        run: RunManifest | None = None,
        dispatch: AgentDispatchRecord | None = None,
        **updates: object,
    ) -> TaskRecord:
        with self.project.session(write=True, dry_run=intent.dry) as s:
            return self.commit(
                s,
                old,
                op,
                intent,
                spec=spec,
                run=run,
                dispatch=dispatch,
                reclaimed=None,
                **updates,
            )

    def commit(
        self,
        s: Projection,
        old: TaskRecord,
        op: str,
        intent: Intent,
        *,
        spec: TaskSpec | None = None,
        run: RunManifest | None = None,
        dispatch: AgentDispatchRecord | None = None,
        reclaimed: list[str] | None = None,
        **updates: object,
    ) -> TaskRecord:
        check_version(s.tasks.items[old.task_id].version, old.version, old.task_id)
        intent.check_strategy(s, spec or old)
        t = TaskRecord.model_validate(
            {
                **old.model_dump(),
                **(spec.model_dump() if spec else {}),
                **updates,
                "version": old.version + 1,
            }
        )
        c = ExperimentChange.model_validate(
            {
                "operation": op,
                "task": t,
                "run": run,
                "dispatch": dispatch,
                "reclaimed": reclaimed or [],
            }
        )
        self.project.experiment(s, c, intent.actor, intent.reason, dry_run=intent.dry)
        return t

    def disk_spec(self, t: TaskSpec) -> TaskSpec:
        return load_spec(self.path(f"tasks/{t.task_id}/task_spec.yaml"))

    def approve(
        self, t: TaskRecord, spec: TaskSpec, digest: str, intent: Intent
    ) -> TaskRecord:
        human(intent.actor)
        if (
            t.status not in {TaskStatus.DRAFT, TaskStatus.VALIDATED}
            or digest != protocol_hash(spec)
            or spec.protocol_hash
            or spec.worktree_path
            or spec.status != t.status
            or spec.task_id != t.task_id
            or spec.protocol_version != t.protocol_version
            or spec.linked_issue_ids != t.linked_issue_ids
        ):
            raise problem(
                "task.status", "Approval requires a matching current draft", 5
            )
        with self.project.session(write=True, dry_run=intent.dry) as s:
            if t.status == TaskStatus.DRAFT:
                t = self.commit(
                    s, t, "validate", intent, spec=spec, status=TaskStatus.VALIDATED
                )
            elif t.spec() != spec:
                raise problem(
                    "task_spec", "Restore the validated protocol before approving it", 5
                )
            return self.commit(
                s,
                t,
                "approve",
                intent,
                status=TaskStatus.PROTOCOL_LOCKED,
                protocol_hash=digest,
            )

    def revise(self, t: TaskRecord, spec: TaskSpec, intent: Intent) -> TaskRecord:
        if (
            t.status != TaskStatus.NEEDS_HUMAN_REVIEW
            or spec.task_id != t.task_id
            or spec.linked_issue_ids != t.linked_issue_ids
            or spec.protocol_version != t.protocol_version + 1
            or spec.protocol_hash
            or spec.status != TaskStatus.DRAFT
        ):
            raise problem(
                "protocol_version",
                "Revision requires the next unlocked draft of this reviewed task",
                5,
            )
        return self.change(
            t,
            "revise",
            intent,
            spec=spec,
            retries=0,
            stop_requested=False,
            queue_position=None,
            pending_repair=None,
            changelog=[
                *t.changelog,
                f"- v{spec.protocol_version} ({intent.actor}): {intent.reason}",
            ],
        )

    def stop(self, t: TaskRecord, intent: Intent) -> TaskRecord:
        if t.status not in {TaskStatus.RUNNING, TaskStatus.QUEUED}:
            raise problem("task.status", "Only queued or running tasks can be stopped")
        return self.change(
            t,
            "stop",
            intent,
            stop_requested=True,
            status=TaskStatus.ABORTED if t.status == TaskStatus.QUEUED else t.status,
        )

    def queue(self, t: TaskRecord, intent: Intent) -> TaskRecord:
        with self.project.session(write=True, dry_run=intent.dry) as s:
            return self.commit(
                s,
                t,
                "queue",
                intent,
                status=TaskStatus.QUEUED,
                queue_position=s.event_count + 1,
            )

    def allocate_archive(self, relative: str) -> Path:
        root = self.path(relative)
        root.mkdir(parents=True, exist_ok=False)
        return root
