import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from rebuttalflow.adapters.agents import ADAPTERS, executable
from rebuttalflow.controller.task_ctrl import Intent, TaskRecord, Tasks, problem
from rebuttalflow.inner_loop.isolation import Worktree
from rebuttalflow.inner_loop.protocol import Diff, guard
from rebuttalflow.models.config import ProjectConfig, Role
from rebuttalflow.models.dispatch import AgentDispatchRecord
from rebuttalflow.models.run import RunManifest
from rebuttalflow.models.task import TaskStatus


def agent_list(cfg: ProjectConfig, project: Path) -> list[dict[str, object]]:
    result: list[dict[str, object]] = []
    for name in ADAPTERS:
        try:
            binary = (
                None
                if name == "manual"
                else executable(
                    cfg.agents, name, (project / cfg.paths.worktree_root).resolve()
                )
            )
            available = True
        except ValueError:
            binary, available = cfg.agents.binaries.get(name), False
        result.append(
            {
                "adapter": name,
                "binary": binary,
                "available": available,
                "default": cfg.agents.default_adapter == name,
                "roles": [r for r, a in cfg.agents.roles.items() if a == name],
            }
        )
    return result


def invoke(
    tasks: Tasks,
    t: TaskRecord,
    tree: Worktree,
    cfg: ProjectConfig,
    intent: Intent,
    role: Role,
    before: Diff,
    previous: RunManifest | None = None,
) -> tuple[TaskRecord, AgentDispatchRecord]:
    if role not in {"coding", "repair"} or intent.dry:
        raise problem(
            "role", "Only live coding and repair dispatches may launch workers", 2
        )
    adapter = cfg.agents.roles.get(role, cfg.agents.default_adapter)
    identifier = "dispatch_" + uuid4().hex
    archive = tasks.allocate_archive("dispatches/" + identifier)
    bundle = archive / "context.json"
    bundle.write_text(
        json.dumps(
            {
                "role": role,
                "task": t.spec().model_dump(mode="json"),
                "instructions": "Implement only the approved entrypoint in this worktree. Do not change the protocol, sensitive files or research state.",
                "sensitive_paths": cfg.sensitive_paths,
                "metrics_output": "REBUTTAL_METRICS_PATH",
                "artifact_output": "REBUTTAL_ARTIFACT_DIR",
                "previous_run": previous.run_id if previous else None,
                "failure_log": str(tasks.path(f"runs/{previous.run_id}/stderr.log"))
                if previous
                else None,
            },
            indent=2,
        )
        + "\n"
    )
    (archive / "before.patch").write_text(before.patch)
    started = datetime.now(UTC)
    if before.violations:
        code, status = None, "rejected_by_guard"
        for name in ("stdout.log", "stderr.log"):
            (archive / name).touch()
        after = before
    else:
        code, status = ADAPTERS[adapter].execute(cfg.agents, tree.path, archive)
        after = guard(tasks, t, tree, cfg.sensitive_paths)
        output = tree.path / t.code.entrypoint
        if (
            status == "succeeded"
            and adapter != "manual"
            and (output.resolve() != output or not output.is_file())
        ):
            after.violations.append(
                "Expected entrypoint is missing or is not a regular worktree file"
            )
    (archive / "after.patch").write_text(after.patch)
    d = AgentDispatchRecord.model_validate(
        {
            "dispatch_id": identifier,
            "role": role,
            "adapter": adapter,
            "target_entity_id": t.task_id,
            "working_dir": str(tree.path),
            "context_bundle_path": str(bundle),
            "expected_output_path": str(tree.path / t.code.entrypoint),
            "started_at": started,
            "finished_at": datetime.now(UTC),
            "exit_code": code,
            "status": "rejected_by_guard" if after.violations else status,
            "diff_summary": after.paths,
            "guard_violations": after.violations,
        }
    )
    updated = tasks.change(
        t,
        "dispatch",
        intent,
        dispatch=d,
        worktree_path=str(tree.path),
        status=t.status if d.status == "succeeded" else TaskStatus.NEEDS_HUMAN_REVIEW,
    )
    return updated, d
