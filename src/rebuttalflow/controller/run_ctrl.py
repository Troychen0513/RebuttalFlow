"""GPU lease changes and FIFO admission are serialized by the project lock."""

import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from pydantic import AwareDatetime, BaseModel, Field

from rebuttalflow.controller.experiment_files import write
from rebuttalflow.controller.task_ctrl import Intent, TaskRecord, Tasks, problem
from rebuttalflow.models.config import ResourceConfig
from rebuttalflow.models.run import Gpu, RunManifest, RunStatus
from rebuttalflow.models.task import TaskStatus
from rebuttalflow.state.snapshot import Projection


class Lease(BaseModel, extra="forbid"):
    run_id: str
    pid: int = Field(gt=0)
    acquired_at: AwareDatetime
    pgid: int | None = Field(default=None, gt=0)

    def live(self) -> bool:
        for pid in (self.pid, -self.pgid if self.pgid else None):
            if pid is not None:
                try:
                    os.kill(pid, 0)
                    if pid > 0:
                        status = subprocess.run(
                            ["ps", "-o", "stat=", "-p", str(pid)],
                            capture_output=True,
                            text=True,
                            check=False,
                            timeout=2,
                        )
                        if status.stdout.lstrip().startswith("Z"):
                            continue
                    return True
                except PermissionError:
                    return True
                except ProcessLookupError:
                    pass
        return False


def account(r: RunManifest, now: datetime) -> float:
    return max(0, (now - r.started_at).total_seconds()) * len(r.gpu_allocation) / 3600


class Runs:
    def __init__(self, tasks: Tasks):
        self.tasks = tasks

    def _recover(
        self, s: Projection, path: Path, lease: Lease, t: TaskRecord
    ) -> TaskRecord:
        reason = (
            f"Reclaimed dead GPU lease {path.name}: run={lease.run_id}, pid={lease.pid}"
        )
        audit = Intent("scheduler", reason)
        run = s.runs.items.get(lease.run_id)
        if run and run.status == RunStatus.RUNNING:
            now = datetime.now(UTC)
            lost = run.model_copy(
                update={
                    "status": RunStatus.ABORTED,
                    "finished_at": now,
                    "failure_reason": "lost_worker",
                    "gpu_hours": account(run, now),
                }
            )
            self.tasks.commit(
                s,
                s.tasks.items[run.task_id],
                "finish",
                audit,
                run=lost,
                status=TaskStatus.NEEDS_HUMAN_REVIEW,
            )
        t = self.tasks.commit(
            s, s.tasks.items[t.task_id], "reclaim", audit, reclaimed=[path.name]
        )
        path.unlink()
        return t

    def start(
        self,
        t: TaskRecord,
        run: RunManifest,
        devices: list[Gpu],
        limits: ResourceConfig,
        intent: Intent,
    ) -> RunManifest:
        tasks = self.tasks
        with tasks.project.session(write=True) as s:
            # A queued request can retain stricter limits, never supersede current policy.
            policy = tasks.project.validate_config().resources
            queued = sorted(
                (x for x in s.tasks.items.values() if x.status == TaskStatus.QUEUED),
                key=lambda x: x.queue_position or 0,
            )
            if not queued or queued[0].task_id != t.task_id:
                raise problem("queue", "Task is not at the head of the local FIFO")
            available = []
            for gpu in sorted({g.id: g for g in devices}.values(), key=lambda g: g.id):
                if (
                    gpu.id not in limits.allowed_gpu_ids
                    or gpu.id not in policy.allowed_gpu_ids
                ):
                    continue
                path = tasks.path(f"state/gpu_{gpu.id}.lock")
                if path.exists():
                    lease = Lease.model_validate_json(path.read_bytes())
                    if lease.live():
                        continue
                    t = self._recover(s, path, lease, t)
                if any(
                    r.status == RunStatus.RUNNING
                    and any(g.get("id") == gpu.id for g in r.gpu_allocation)
                    for r in s.runs.items.values()
                ):
                    continue  # Missing metadata is not evidence that a device is idle.
                if gpu.free_gb >= t.budget.max_gpu_memory_gb + max(
                    limits.gpu_memory_margin_gb, policy.gpu_memory_margin_gb
                ):
                    available.append(gpu)
            count = t.budget.gpu_count
            seconds = (
                min(
                    t.budget.max_wall_time_minutes,
                    limits.max_wall_time_minutes,
                    policy.max_wall_time_minutes,
                )
                * 60
            )
            if count:
                spent = {
                    r.run_id: (
                        r.reserved_seconds * len(r.gpu_allocation) / 3600
                        if r.status == RunStatus.RUNNING
                        else r.gpu_hours
                    )
                    for r in s.runs.items.values()
                }
                remaining = min(
                    min(limits.max_gpu_hours, policy.max_gpu_hours)
                    - sum(spent.values()),
                    t.budget.max_gpu_hours
                    - sum(
                        spent[r.run_id]
                        for r in s.runs.items.values()
                        if r.task_id == t.task_id
                    ),
                )
                if remaining <= 0 or len(available) < count:
                    raise problem(
                        "gpu_budget",
                        "Insufficient free allowed GPUs, memory or GPU-hours; task remains queued",
                        3,
                    )
                seconds = min(seconds, remaining * 3600 / count)
            allocated = available[:count]
            now = datetime.now(UTC)
            run = run.model_copy(
                update={
                    "started_at": now,
                    "status": RunStatus.RUNNING,
                    "reserved_seconds": seconds,
                    "gpu_allocation": [g.model_dump(mode="json") for g in allocated],
                    "environment": run.environment.model_copy(
                        update={"driver": allocated[0].driver if allocated else None}
                    ),
                }
            )
            lease = Lease(run_id=run.run_id, pid=os.getpid(), acquired_at=now)
            acquired = []
            log_size = tasks.ws.log.stat().st_size
            try:
                for g in allocated:
                    acquired.append(
                        write(
                            tasks.ws, f"state/gpu_{g.id}.lock", lease.model_dump_json()
                        )
                    )
                tasks.commit(
                    s,
                    t,
                    "start",
                    intent,
                    run=run,
                    status=TaskStatus.RUNNING,
                    queue_position=None,
                )
            except BaseException:
                # The project lock excludes other appenders. Release only if it is
                # certain that no start event reached the log; otherwise preserve
                # the lease for orphan reconciliation after the owner exits.
                try:
                    untouched = tasks.ws.log.stat().st_size == log_size
                except OSError:
                    untouched = False
                if untouched:
                    for path in acquired:
                        path.unlink(missing_ok=True)
                raise
            return run

    def worker_started(self, run: RunManifest, pid: int) -> None:
        if run.gpu_allocation:
            with self.tasks.project.session(write=True):
                for g in run.gpu_allocation:
                    relative = f"state/gpu_{g['id']}.lock"
                    lease = Lease.model_validate_json(
                        self.tasks.path(relative).read_bytes()
                    )
                    if lease.run_id != run.run_id:
                        raise problem(
                            "gpu_lease", "GPU reservation no longer matches run"
                        )
                    write(
                        self.tasks.ws,
                        relative,
                        lease.model_copy(update={"pgid": pid}).model_dump_json(),
                    )

    def finish(
        self, run: RunManifest, intent: Intent
    ) -> tuple[TaskRecord, RunManifest]:
        tasks = self.tasks
        with tasks.project.session(write=True) as s:
            t = s.tasks.items[run.task_id]
            if t.stop_requested:
                run = run.model_copy(
                    update={
                        "status": RunStatus.ABORTED,
                        "failure_reason": "stop_requested",
                    }
                )
            status = {
                RunStatus.SUCCEEDED: TaskStatus.COMPLETED,
                RunStatus.TIMED_OUT: TaskStatus.TIMED_OUT,
                RunStatus.ABORTED: TaskStatus.ABORTED,
                RunStatus.NEEDS_HUMAN_REVIEW: TaskStatus.NEEDS_HUMAN_REVIEW,
            }.get(run.status, TaskStatus.FAILED)
            t = tasks.commit(s, t, "finish", intent, run=run, status=status)
            for g in run.gpu_allocation:
                path = tasks.path(f"state/gpu_{g['id']}.lock")
                if (
                    path.exists()
                    and Lease.model_validate_json(path.read_bytes()).run_id
                    == run.run_id
                ):
                    path.unlink()
            return t, run
