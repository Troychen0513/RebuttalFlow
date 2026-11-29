import hashlib
import json
import math
import platform
import re
import shlex
import sys
from datetime import UTC, datetime
from importlib.metadata import distributions
from pathlib import Path
from uuid import uuid4

from pydantic import JsonValue

from rebuttalflow.controller.artifacts import digest
from rebuttalflow.controller.run_ctrl import account
from rebuttalflow.controller.task_ctrl import problem
from rebuttalflow.inner_loop.isolation import Worktree, git
from rebuttalflow.inner_loop.protocol import Diff
from rebuttalflow.models.config import ProjectConfig
from rebuttalflow.models.run import EnvInfo, RunManifest, RunStatus
from rebuttalflow.models.task import TaskSpec


def prepare(
    task: TaskSpec,
    cfg: ProjectConfig,
    tree: Worktree,
    diff: Diff,
    repair: dict[str, JsonValue] | None,
) -> RunManifest:
    entry = tree.path / task.code.entrypoint
    if (
        entry.resolve() != entry
        or not entry.is_file()
        or not entry.is_relative_to(tree.path)
    ):
        raise problem(
            "entrypoint",
            "Expected an existing regular file inside the approved worktree",
            2,
        )
    now = datetime.now(UTC)
    command = (
        [sys.executable, "-B", str(entry)] if entry.suffix == ".py" else [str(entry)]
    )
    deps = {
        pkg.metadata["Name"]: pkg.version
        for pkg in distributions()
        if pkg.metadata["Name"]
    }
    cuda = next(
        (v for k, v in deps.items() if k.startswith("nvidia-cuda-runtime")), None
    )
    return RunManifest(
        run_id=now.strftime("run_%Y%m%d_%H%M%S_") + uuid4().hex[:12],
        task_id=task.task_id,
        protocol_version=task.protocol_version,
        protocol_hash=task.protocol_hash or "",
        git_commit=git(tree.path, "rev-parse", "HEAD").strip(),
        worktree_dirty=bool(diff.paths),
        code_patch_sha256="sha256:"
        + hashlib.sha256(diff.patch.encode("utf-8")).hexdigest(),
        command=command,
        environment=EnvInfo(
            python=platform.python_version(), cuda=cuda, dependencies=deps
        ),
        dataset_checksum=task.protocol.dataset.checksum if task.protocol else None,
        seed=task.protocol.seeds[0] if task.protocol and task.protocol.seeds else None,
        config_checksum="sha256:" + digest(cfg.model_dump(mode="json")),
        started_at=now,
        auto_repair_record=repair,
    )


def setup(root: Path, run: RunManifest, delta: Diff) -> dict[str, str]:
    (root / "artifacts").mkdir()
    (root / "code.patch").write_bytes(delta.patch.encode("utf-8"))
    (root / "command.txt").write_text(shlex.join(run.command) + "\n")
    return {
        "CUDA_VISIBLE_DEVICES": ",".join(str(g["id"]) for g in run.gpu_allocation),
        "REBUTTAL_METRICS_PATH": str(root / "metrics.json"),
        "REBUTTAL_ARTIFACT_DIR": str(root / "artifacts"),
        "REBUTTAL_SEED": str(run.seed) if run.seed is not None else "",
    }


def failure(root: Path) -> str:
    engineering = False
    for name in ("stderr.log", "stdout.log"):
        with (root / name).open(errors="replace") as stream:
            for line in stream:
                if re.search(
                    "CUDA out of memory|OutOfMemoryError", line, re.IGNORECASE
                ):
                    return "oom"
                if re.match(
                    r"^(SyntaxError|IndentationError|FileNotFoundError|ModuleNotFoundError):",
                    line,
                ):
                    engineering = True
    return "engineering_error" if engineering else "execution_error"


def outcome(root: Path, run: RunManifest, code: int | None, status: str) -> RunManifest:
    now = datetime.now(UTC)
    metrics = root / "metrics.json"
    notices = []
    if metrics.is_symlink() or (metrics.exists() and not metrics.is_file()):
        raise problem("metrics", "Metrics output is not a regular file", 2)
    if not metrics.exists():
        notices.append("No metrics reported")
        metrics.write_text("{}\n")
    try:
        values = json.loads(metrics.read_bytes())
        if not isinstance(values, dict):
            raise TypeError
        for key, value in values.items():
            if isinstance(value, (float, int)) and (
                value < 0 or not math.isfinite(value)
            ):
                notices.append(f"Negative or nonfinite metric: {key}={value}")
    except (ValueError, OverflowError, TypeError):
        notices.append("Invalid metrics JSON; original output retained")
    return run.model_copy(
        update={
            "status": RunStatus(status),
            "exit_code": code,
            "finished_at": now,
            "failure_reason": failure(root)
            if status == "failed"
            else status
            if status != "succeeded"
            else None,
            "gpu_hours": account(run, now),
            "metrics_path": f"runs/{run.run_id}/metrics.json",
            "metrics_sha256": "sha256:"
            + hashlib.sha256(metrics.read_bytes()).hexdigest(),
            "notices": notices,
        }
    )
