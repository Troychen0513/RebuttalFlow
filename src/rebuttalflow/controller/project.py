from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from math import isfinite
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from rebuttalflow.controller.artifacts import materialize
from rebuttalflow.controller.experiment_files import project_files, write
from rebuttalflow.controller.research_files import research_files
from rebuttalflow.models.approval import Ticket
from rebuttalflow.models.config import ProjectConfig
from rebuttalflow.models.events import StateEvent
from rebuttalflow.state.errors import StateError, invalid_schema
from rebuttalflow.state.event_log import append_event, create_log
from rebuttalflow.state.experiment import ExperimentChange
from rebuttalflow.state.locking import locked
from rebuttalflow.state.outer import Change
from rebuttalflow.state.research import ResearchChange
from rebuttalflow.state.snapshot import (
    Projection,
    apply_approval,
    apply_experiment,
    apply_outer,
    apply_research,
    clean_temp_files,
    replay,
    stale_snapshots,
    write_snapshot,
)
from rebuttalflow.state.workspace import Workspace

__all__ = ["Project", "StateError"]


class Project:
    def __init__(self, project_dir: Path, *, lock_timeout: float = 10.0):
        if not isfinite(lock_timeout) or lock_timeout < 0:
            raise StateError(
                "invalid_timeout",
                "lock_timeout",
                "Expected a finite nonnegative timeout",
                "Use a number of seconds, or zero to fail immediately.",
                2,
            )
        self.workspace = Workspace(project_dir.resolve())
        self.lock_timeout = lock_timeout

    def init(
        self, *, dry_run: bool = False, forum_id: str | None = None
    ) -> dict[str, object]:
        ws = self.workspace
        try:
            config = ProjectConfig(project_name=ws.project_dir.name or "project")
            config.openreview.forum_id = forum_id
        except ValidationError as exc:
            raise invalid_schema(exc, "config") from exc
        ws.prepare(dry_run=dry_run)
        if not dry_run:
            with locked(ws.state / ".lock", self.lock_timeout):
                ws.scaffold(config)
                create_log(ws.log)
                self._write_all(Projection())
        return {"workspace": str(ws.root), "dry_run": dry_run}

    def validate_config(self) -> ProjectConfig:
        return self.workspace.config()

    @contextmanager
    def _locked(self, *, dry_run: bool) -> Iterator[None]:
        state = self.workspace.state
        if not state.is_dir():
            raise StateError(
                "not_initialized",
                str(state),
                "Missing workspace state directory",
                "Run rebuttal init in the project directory.",
            )
        lock = state / ".lock"
        if dry_run and not lock.exists():
            raise StateError(
                "missing_lock",
                str(lock),
                "Dry-run will not create a lock file",
                "Run state rebuild once to initialize the runtime lock.",
            )
        with locked(lock, self.lock_timeout):
            yield

    @contextmanager
    def session(
        self, *, write: bool = False, dry_run: bool = False
    ) -> Iterator[Projection]:
        ws = self.workspace
        with self._locked(dry_run=dry_run):
            state = replay(ws.log)
            stale = stale_snapshots(ws.state, state)
            if stale or any(ws.state.glob("*.tmp")):
                if write and not dry_run:
                    self._write_all(state)
                elif not dry_run:
                    raise StateError(
                        "rebuild_required",
                        str(ws.state),
                        "Stale snapshots or temporary files detected",
                        "Run rebuttal state rebuild to recover the committed history.",
                    )
            yield state

    def _write_all(self, state: Projection) -> None:
        self._approval_files(state)
        research_files(self.workspace, state.research)
        project_files(self.workspace, state)
        if state.outer.last_event_id:
            materialize(self.workspace, state.outer)
        for name, snapshot in state.snapshots().items():
            write_snapshot(self.workspace.state / name, snapshot)
        clean_temp_files(self.workspace.state)

    def _approval_files(self, state: Projection) -> None:
        for ticket in state.approvals.items.values():
            write(
                self.workspace,
                f"approvals/{ticket.approval_id}.json",
                ticket.model_dump_json(indent=2) + "\n",
            )

    def _changed_snapshots(self, s: Projection, eid: str) -> None:
        if s.approvals.last_event_id == eid:
            self._approval_files(s)
        for name, snapshot in s.snapshots().items():
            if getattr(snapshot, "last_event_id", None) == eid:
                write_snapshot(self.workspace.state / name, snapshot)

    def approval(self, s: Projection, ticket: Ticket, actor: str, reason: str) -> None:
        old = s.approvals.items.get(ticket.approval_id)
        event = StateEvent(
            event_id="evt_" + uuid4().hex,
            timestamp=datetime.now(UTC),
            actor=actor,
            reason=reason,
            entity_type="approval",
            entity_id=ticket.approval_id,
            action="update" if old else "approve",
            old_state=old.status if old else None,
            new_state=ticket.status,
            payload=ticket.model_dump(mode="json"),
        )
        apply_approval(s, event)
        append_event(self.workspace.log, event)
        if ticket.status == "invalidated":
            materialize(self.workspace, s.outer, Change(operation="audit"))
        self._changed_snapshots(s, event.event_id)

    def commit_outer(
        self,
        state: Projection,
        change: Change,
        actor: str,
        reason: str,
        *,
        dry_run: bool,
    ) -> None:
        """Apply one validated batch inside the caller's locked session."""
        try:
            event = StateEvent(
                event_id="evt_" + uuid4().hex,
                timestamp=datetime.now(UTC),
                actor=actor,
                reason=reason,
                entity_type="outer_loop",
                entity_id="workspace",
                action="update",
                old_state=state.outer.last_event_id,
                new_state=change.operation,
                payload=change.model_dump(mode="json"),
            )
            apply_outer(state, event)
        except ValidationError as exc:
            raise invalid_schema(exc, "outer_loop") from exc
        if not dry_run:
            ws = self.workspace
            append_event(ws.log, event)
            materialize(ws, state.outer, change)
            self._changed_snapshots(state, event.event_id)

    def experiment(
        self,
        state: Projection,
        change: ExperimentChange,
        actor: str,
        reason: str,
        *,
        dry_run: bool = False,
    ) -> None:
        old = state.tasks.items.get(change.task.task_id)
        event = StateEvent(
            event_id="evt_" + uuid4().hex,
            timestamp=datetime.now(UTC),
            actor=actor,
            reason=reason,
            entity_type="task",
            entity_id=change.task.task_id,
            action=change.action(old),
            old_state=old.status if old else None,
            new_state=change.task.status,
            payload=change.model_dump(mode="json"),
        )
        apply_experiment(state, event)
        if not dry_run:
            ws = self.workspace
            append_event(ws.log, event)
            project_files(ws, state, change)
            for name, snapshot in state.snapshots().items():
                if getattr(snapshot, "last_event_id", None) == event.event_id:
                    write_snapshot(ws.state / name, snapshot)

    def research(
        self,
        s: Projection,
        c: ResearchChange,
        actor: str,
        reason: str,
        *,
        dry_run: bool = False,
    ) -> None:
        event = StateEvent(
            event_id="evt_" + uuid4().hex,
            timestamp=datetime.now(UTC),
            actor=actor,
            reason=reason,
            entity_type="research",
            entity_id="workspace",
            action="update",
            old_state=s.research.last_event_id,
            new_state=c.operation,
            payload=c.model_dump(mode="json"),
        )
        try:
            apply_research(s, event)
        except ValueError as exc:
            raise StateError(
                "invalid_research_change",
                c.operation,
                str(exc),
                "Inspect current records and revise the proposal.",
                3,
            ) from exc
        if not dry_run:
            append_event(self.workspace.log, event)
            if c.evidence or c.claim or c.build:
                research_files(self.workspace, s.research)
            if c.dispatch:
                write(
                    self.workspace,
                    f"dispatches/{c.dispatch.dispatch_id}/manifest.json",
                    c.dispatch.model_dump_json(indent=2) + "\n",
                )
            if s.outer.last_event_id == event.event_id:
                materialize(self.workspace, s.outer, Change(operation="audit"))
            self._changed_snapshots(s, event.event_id)

    def rebuild(self, *, dry_run: bool = False) -> dict[str, object]:
        with self._locked(dry_run=dry_run):
            state = replay(self.workspace.log)
            if not dry_run:
                self._write_all(state)
            return {
                "events": state.event_count,
                "snapshots": list(state.snapshots()),
                "dry_run": dry_run,
            }

    def status(self, *, dry_run: bool = False) -> dict[str, dict[str, int]]:
        with self.session(dry_run=dry_run) as state:
            return {
                "issues": dict(Counter(i.status for i in state.issues.items.values())),
                "tasks": dict(Counter(t.status for t in state.tasks.items.values())),
                "runs": dict(Counter(r.status for r in state.runs.items.values())),
                "evidence": dict(
                    Counter(
                        e.validation_status for e in state.research.evidence.values()
                    )
                ),
            }
