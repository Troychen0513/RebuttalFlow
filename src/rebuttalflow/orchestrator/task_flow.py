import math
import time
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from uuid import uuid4

from pydantic import JsonValue

from rebuttalflow.adapters.process import launch
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.run_ctrl import Runs, account
from rebuttalflow.controller.task_ctrl import Intent, TaskRecord, Tasks, problem
from rebuttalflow.inner_loop import runner
from rebuttalflow.inner_loop.isolation import Worktree, git
from rebuttalflow.inner_loop.protocol import Diff, guard, protocol_hash, validate_paths
from rebuttalflow.inner_loop.scheduler import GpuProbe, NvidiaSmiProbe
from rebuttalflow.models.dispatch import AgentDispatchRecord
from rebuttalflow.models.run import RunManifest, RunStatus
from rebuttalflow.models.task import TaskSpec, TaskStatus
from rebuttalflow.orchestrator.dispatcher import invoke


class TaskFlow:
    def __init__(self, project: Project, probe: GpuProbe | None = None):
        self.tasks = Tasks(project)
        self.runs = Runs(self.tasks)
        self.cfg = project.validate_config()
        self.probe = probe or NvidiaSmiProbe()

    def tree(self, t: TaskSpec) -> Worktree:
        return Worktree(self.tasks.ws.project_dir, self.cfg, t)

    def validate(self, t: TaskRecord) -> TaskSpec:
        spec = self.tasks.disk_spec(t)
        validate_paths(spec, self.cfg.sensitive_paths)
        tree = self.tree(spec)
        if (
            t.task_id != spec.task_id
            or t.protocol_version != spec.protocol_version
            or spec.linked_issue_ids != t.linked_issue_ids
            or (
                t.protocol_hash
                and (
                    protocol_hash(spec) != t.protocol_hash
                    or spec.protocol_hash != t.protocol_hash
                )
            )
        ):
            raise problem(
                "task_spec", "File does not match registered task or protocol", 5
            )
        return spec.model_copy(
            update={"code": spec.code.model_copy(update={"base_commit": tree.base})}
        )

    def approve(self, t: TaskRecord, intent: Intent) -> TaskRecord:
        spec = self.validate(t)
        return self.tasks.approve(t, spec, protocol_hash(spec), intent)

    def _guard(self, t: TaskRecord, tree: Worktree) -> Diff:
        try:
            tree.ensure()
        except (StateError, OSError) as exc:
            return Diff([], [str(exc)], "")
        return guard(self.tasks, t, tree, self.cfg.sensitive_paths)

    def dispatch(
        self, t: TaskRecord, intent: Intent
    ) -> AgentDispatchRecord | dict[str, object]:
        if t.status != TaskStatus.PROTOCOL_LOCKED:
            raise problem(
                "task.status", "Coding dispatch requires an approved locked task", 5
            )
        with self.tasks.worker(t, dry=intent.dry):
            t = self.tasks.get(t.task_id, t.version, dry=intent.dry)
            tree = self.tree(t)
            if intent.dry:
                return {
                    "dry_run": True,
                    "role": "coding",
                    "worktree": str(tree.path),
                    "task": t.task_id,
                }
            _, record = invoke(
                self.tasks, t, tree, self.cfg, intent, "coding", self._guard(t, tree)
            )
            return record

    def checked(self, t: TaskRecord, tree: Worktree, intent: Intent) -> Diff:
        diff = self._guard(t, tree)
        if diff.violations:
            archive = self.tasks.allocate_archive(
                f"tasks/{t.task_id}/guards/{uuid4().hex}"
            )
            (archive / "code.patch").write_text(diff.patch)
            (archive / "violations.txt").write_text("\n".join(diff.violations))
            self.tasks.change(
                t,
                "guard",
                Intent(intent.actor, f"{intent.reason}; see {archive}"),
                status=TaskStatus.NEEDS_HUMAN_REVIEW,
            )
            raise problem("guard", "; ".join(diff.violations), 5)
        return diff

    def run(
        self,
        t: TaskRecord,
        intent: Intent,
        *,
        with_repair: bool = False,
        wait_seconds: float = 0,
    ) -> RunManifest | dict[str, object]:
        if not math.isfinite(wait_seconds) or wait_seconds < 0:
            raise problem("wait_seconds", "Specify a finite nonnegative queue wait", 2)
        if t.status not in {TaskStatus.PROTOCOL_LOCKED, TaskStatus.QUEUED}:
            raise problem(
                "task.status", "Execution requires an approved or queued task", 5
            )
        with self.tasks.worker(t, dry=intent.dry):
            t = self.tasks.get(t.task_id, t.version, dry=intent.dry)
            tree = self.tree(t)
            if intent.dry:
                return {
                    "dry_run": True,
                    "task": t.task_id,
                    "worktree": str(tree.path),
                    "with_repair": with_repair,
                }
            repair: dict[str, JsonValue] | None = t.pending_repair
            deadline = time.monotonic() + wait_seconds
            while True:
                diff = self.checked(t, tree, intent)
                run = runner.prepare(t, self.cfg, tree, diff, repair)
                if t.status != TaskStatus.QUEUED:
                    t = self.tasks.queue(t, intent)
                devices = self.probe.devices() if t.budget.gpu_count else []
                try:
                    run = self.runs.start(t, run, devices, self.cfg.resources, intent)
                except StateError as exc:
                    remaining = deadline - time.monotonic()
                    if exc.path not in {"queue", "gpu_budget"} or remaining <= 0:
                        raise
                    time.sleep(min(1, remaining))
                    t = self.tasks.get(t.task_id)
                    if t.status != TaskStatus.QUEUED:
                        raise problem("queue", "Task left the queue")
                    continue
                try:
                    archive = self.tasks.allocate_archive("runs/" + run.run_id)
                    extra = runner.setup(archive, run, diff)
                    code, status = launch(
                        run.command,
                        tree.path,
                        archive,
                        max(
                            0,
                            run.reserved_seconds
                            - (datetime.now(UTC) - run.started_at).total_seconds(),
                        ),
                        prefixes=self.cfg.agents.scrub_prefixes,
                        extra=extra,
                        cancelled=self._stop_poller(t.task_id),
                        started=partial(self.runs.worker_started, run),
                    )
                    run = runner.outcome(archive, run, code, status)
                    after = guard(self.tasks, t, tree, self.cfg.sensitive_paths)
                    if after.violations:
                        (archive / "rejected.patch").write_text(after.patch)
                        run = run.model_copy(
                            update={
                                "status": RunStatus.NEEDS_HUMAN_REVIEW,
                                "failure_reason": "post_run_guard",
                                "notices": [*run.notices, *after.violations],
                            }
                        )
                except BaseException as exc:
                    now = datetime.now(UTC)
                    self.runs.finish(
                        run.model_copy(
                            update={
                                "finished_at": now,
                                "status": RunStatus.ABORTED,
                                "failure_reason": type(exc).__name__,
                                "gpu_hours": account(run, now),
                            }
                        ),
                        intent,
                    )
                    raise
                t, run = self.runs.finish(run, intent)
                if run.status != RunStatus.FAILED:
                    return run
                if (
                    run.failure_reason != "engineering_error"
                    or t.retries >= t.budget.max_retries
                    or not with_repair
                ):
                    self.tasks.change(
                        t, "guard", intent, status=TaskStatus.NEEDS_HUMAN_REVIEW
                    )
                    return run
                prior = self.checked(t, tree, intent)
                t = self.tasks.change(t, "repair", intent, retries=t.retries + 1)
                t, d = invoke(
                    self.tasks, t, tree, self.cfg, intent, "repair", prior, run
                )
                if d.status != "succeeded" or d.adapter == "manual":
                    if d.status == "succeeded":
                        self.tasks.change(
                            t, "guard", intent, status=TaskStatus.NEEDS_HUMAN_REVIEW
                        )
                    return run
                repair = {
                    "previous_run": run.run_id,
                    "dispatch_id": d.dispatch_id,
                    "reason": run.failure_reason,
                    "before_patch": f"dispatches/{d.dispatch_id}/before.patch",
                    "after_patch": f"dispatches/{d.dispatch_id}/after.patch",
                    "before_commit": run.git_commit,
                    "after_commit": git(tree.path, "rev-parse", "HEAD").strip(),
                    "sensitive_paths_touched": False,
                }
                t = self.tasks.change(t, "repair", intent, pending_repair=repair)

    def stop_requested(self, key: str) -> bool:
        return self.tasks.get(key).stop_requested

    def _stop_poller(self, key: str) -> Callable[[], bool]:
        """Builds a cancellation poller backed by append-only log stat caching.

        Args:
            key: Task identifier being executed.

        Returns:
            A zero-argument predicate returning True once stop is requested.
        """
        log = self.tasks.ws.log
        seen: tuple[int, int, int] | None = None

        def marker() -> tuple[int, int, int] | None:
            try:
                st = log.stat()
                return (st.st_ino, st.st_size, st.st_mtime_ns)
            except OSError:
                return None

        def cancelled() -> bool:
            nonlocal seen
            current = marker()
            if seen is not None and current is not None and current == seen:
                return False
            try:
                stopped = self.stop_requested(key)
            except StateError as exc:
                # Defer transient lock contention to the next poll tick instead
                # of aborting an active run.
                if exc.code == "lock_timeout":
                    return False
                raise
            if not stopped:
                seen = current
            return stopped

        return cancelled
