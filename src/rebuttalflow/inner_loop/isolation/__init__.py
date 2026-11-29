"""Only operate on registered per-task worktrees of the configured repository."""

import os
import re
import subprocess
from pathlib import Path

from rebuttalflow.controller.task_ctrl import problem
from rebuttalflow.models.config import ProjectConfig
from rebuttalflow.models.task import TaskSpec


def git(root: Path, *args: str, diff: bool = False) -> str:
    cmd = [
        "git",
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "core.fsmonitor=false",
        "-C",
        str(root),
        *args,
    ]
    env = {
        "PATH": os.pathsep.join(p for p in os.get_exec_path() if os.path.isabs(p)),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_TERMINAL_PROMPT": "0",
    }
    try:
        result = subprocess.run(
            cmd, check=False, capture_output=True, env=env, timeout=30
        )
    except subprocess.TimeoutExpired as exc:
        raise problem("git", "Git operation exceeded its 30-second timeout") from exc
    if result.returncode not in ((0, 1) if diff else (0,)):
        raise problem(
            "git",
            result.stderr.decode(errors="replace").strip() or "Git command failed",
        )
    return result.stdout.decode(errors="replace")


class Worktree:
    def __init__(self, project: Path, config: ProjectConfig, task: TaskSpec):
        self.repo = (project / config.paths.code_root).resolve()
        if (self.repo / task.code.repository).resolve() != self.repo or Path(
            git(self.repo, "rev-parse", "--show-toplevel").strip()
        ).resolve() != self.repo:
            raise problem(
                "code.repository", "Use the configured Git repository root", 2
            )
        root = project / config.paths.worktree_root
        self.path = root / f"{task.task_id}-v{task.protocol_version}"
        if (
            self.path.resolve() != self.path
            or root == self.repo
            or self.repo.is_relative_to(self.path)
            or ".git" in root.parts
            or (
                root.is_relative_to(project / ".rebuttal")
                and not root.is_relative_to(project / ".rebuttal/worktrees")
            )
        ):
            raise problem(
                "worktree_root", "Use a dedicated nonsymlink worktree directory", 2
            )
        self.branch = f"rebuttal/{task.task_id}-v{task.protocol_version}"
        self.base = git(
            self.repo,
            "rev-parse",
            "--verify",
            "--end-of-options",
            task.code.base_commit + "^{commit}",
        ).strip()
        if not re.fullmatch("[0-9a-f]{40,64}", self.base):
            raise problem("base_commit", "Cannot resolve the Git commit", 2)

    def ensure(self) -> None:
        if not self.path.exists():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            git(
                self.repo,
                "worktree",
                "add",
                "-b",
                self.branch,
                str(self.path),
                self.base,
            )
        self.verify()

    def verify(self) -> None:
        common = git(
            self.repo, "rev-parse", "--path-format=absolute", "--git-common-dir"
        ).strip()
        if (
            self.path.resolve() != self.path
            or not (self.path / ".git").is_file()
            or git(
                self.path, "rev-parse", "--path-format=absolute", "--git-common-dir"
            ).strip()
            != common
            or Path(git(self.path, "rev-parse", "--show-toplevel").strip()).resolve()
            != self.path
            or git(self.path, "symbolic-ref", "--short", "HEAD").strip() != self.branch
        ):
            raise problem("worktree", "Not the task's registered isolated branch")
        git(self.path, "merge-base", "--is-ancestor", self.base, "HEAD")

    def cleanup(self) -> None:
        self.verify()
        git(
            self.repo, "worktree", "remove", str(self.path)
        )  # Never force-delete worker edits.
