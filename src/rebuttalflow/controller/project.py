from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from math import isfinite
from pathlib import Path

from pydantic import ValidationError

from rebuttalflow.models.config import ProjectConfig
from rebuttalflow.state.errors import StateError, invalid_schema
from rebuttalflow.state.event_log import create_log
from rebuttalflow.state.locking import locked
from rebuttalflow.state.snapshot import (
    Projection,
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

    def init(self, *, dry_run: bool = False) -> dict[str, object]:
        ws = self.workspace
        try:
            config = ProjectConfig(project_name=ws.project_dir.name or "project")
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
        for name, snapshot in state.snapshots().items():
            write_snapshot(self.workspace.state / name, snapshot)
        clean_temp_files(self.workspace.state)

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
                "evidence": {},
            }
