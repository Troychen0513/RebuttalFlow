from dataclasses import dataclass
from fnmatch import fnmatchcase
from functools import cache
from pathlib import Path, PurePosixPath

from rebuttalflow.controller.project import StateError
from rebuttalflow.controller.task_ctrl import TaskRecord, Tasks, problem, protocol_hash
from rebuttalflow.inner_loop.isolation import Worktree, git
from rebuttalflow.models.task import TaskSpec

__all__ = ["Diff", "guard", "inspect", "protocol_hash", "validate_paths"]


def matches(name: str, pattern: str) -> bool:
    parts, globs = name.split("/"), pattern.split("/")

    @cache
    def match(i: int, j: int) -> bool:
        if j == len(globs):
            return i == len(parts)
        if globs[j] == "**":
            return match(i, j + 1) or (i < len(parts) and match(i + 1, j))
        return (
            i < len(parts) and fnmatchcase(parts[i], globs[j]) and match(i + 1, j + 1)
        )

    return match(0, 0)


def validate_paths(t: TaskSpec, sensitive: list[str]) -> None:
    for path in [t.code.entrypoint, *t.code.allowed_edit_paths, *sensitive]:
        if (
            PurePosixPath(path).is_absolute()
            or any(p in {"", ".", "..", ".git", ".rebuttal"} for p in path.split("/"))
            or "\x00" in path
            or "\\" in path
        ):
            raise problem("code.paths", f"Unsafe repository-relative path: {path}", 2)
    if t.hypothesis == "TODO" or "TODO" in t.acceptance_criteria:
        raise problem(
            "task_spec", "Replace draft placeholders before requesting approval", 2
        )
    if t.task_type == "empirical" and (
        not t.protocol or not t.protocol.seeds or not t.protocol.metrics
    ):
        raise problem(
            "task.protocol", "Provide a dataset, seeds and metrics before approval", 2
        )


@dataclass
class Diff:
    paths: list[str]
    violations: list[str]
    patch: str


def inspect(tree: Worktree, task: TaskSpec, sensitive: list[str]) -> Diff:
    tree.verify()

    def names(*args: str) -> set[str]:
        return set(filter(None, git(tree.path, *args).split("\0")))

    args = ["--no-ext-diff", "--no-textconv", "--no-renames"]
    changed = names("diff", *args, "--name-only", "-z", tree.base, "--")
    staged = names("diff", "--cached", *args, "--name-only", "-z", tree.base, "--")
    others = names("ls-files", "--others", "-z")
    hidden = {
        entry[2:]
        for entry in names("ls-files", "-v", "-z")
        if entry[0].islower() or entry[0] == "S"
    }
    paths = sorted(changed | staged | others | hidden)
    patch = git(tree.path, "diff", *args, "--binary", tree.base, "--")
    violations = []
    for name in paths:
        p = tree.path / name
        if (
            name in hidden
            or p.resolve() != p
            or (p.exists() and not p.is_file())
            or ".rebuttal" in Path(name).parts
            or not any(matches(name, g) for g in task.code.allowed_edit_paths)
            or any(matches(name, g) for g in sensitive)
        ):
            violations.append(name)
        if name in others and p.resolve() == p and p.is_file():
            patch += git(
                tree.path,
                "diff",
                "--no-index",
                *args,
                "--binary",
                "--",
                "/dev/null",
                name,
                diff=True,
            )
    if staged - changed:
        patch += git(tree.path, "diff", "--cached", *args, tree.base, "--")
    return Diff(paths, violations, patch)


def guard(tasks: Tasks, t: TaskRecord, tree: Worktree, sensitive: list[str]) -> Diff:
    try:
        result = inspect(tree, t, sensitive)
        # Compare to the approved event payload, not to a worker-supplied hash.
        if tasks.disk_spec(t) != t.file_spec():
            result.violations.append("task_spec.yaml: locked protocol changed")
        return result
    except (StateError, OSError, RuntimeError) as exc:
        return Diff([], [str(exc)], "")
