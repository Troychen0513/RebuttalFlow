from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError

from rebuttalflow.models.config import ProjectConfig
from rebuttalflow.state.atomic_io import atomic_write
from rebuttalflow.state.errors import StateError, invalid_schema

DIRECTORIES = (
    "raw_reviews",
    "issues",
    "tasks",
    "runs",
    "dispatches",
    "evidence",
    "claims",
    "results",
    "drafts",
    "audits",
    "approvals",
    "reports",
)


@dataclass(frozen=True)
class Workspace:
    project_dir: Path

    @property
    def root(self) -> Path:
        return self.project_dir / ".rebuttal"

    @property
    def state(self) -> Path:
        return self.root / "state"

    @property
    def log(self) -> Path:
        return self.state / "events.jsonl"

    def prepare(self, *, dry_run: bool) -> None:
        if not self.project_dir.is_dir():
            raise StateError(
                "invalid_path",
                str(self.project_dir),
                "Missing project directory",
                "Pass an existing directory with --project-dir.",
                2,
            )
        try:
            if self.root.exists():
                raise FileExistsError
            if not dry_run:
                self.root.mkdir(mode=0o700)
                self.state.mkdir()
        except FileExistsError as exc:
            raise StateError(
                "already_initialized",
                str(self.root),
                "Workspace already exists",
                "Use status or inspect the existing workspace; init never overwrites it.",
            ) from exc

    def scaffold(self, config: ProjectConfig) -> None:
        for name in DIRECTORIES:
            (self.root / name).mkdir()
        atomic_write(
            self.root / "config.yaml",
            yaml.safe_dump(config.model_dump(mode="json"), sort_keys=False),
        )
        atomic_write(
            self.root / "README.md",
            "# RebuttalFlow workspace\n\nUse the rebuttal CLI to change state. Do not edit state/events.jsonl.\n",
        )
        atomic_write(
            self.root / ".gitignore",
            "state/.lock\nstate/task_*.lock\nstate/workflow.lock\n*.tmp\nruns/*/artifacts/\ngpu_*.lock\nworktrees/\n",
        )

    def config(self) -> ProjectConfig:
        path = self.root / "config.yaml"
        try:
            config = ProjectConfig.model_validate(
                yaml.safe_load(path.read_text(encoding="utf-8"))
            )
        except ValidationError as exc:
            raise invalid_schema(exc, str(path)) from exc
        except (yaml.YAMLError, ValueError) as exc:
            mark = exc.problem_mark if isinstance(exc, yaml.MarkedYAMLError) else None
            raise StateError(
                "invalid_yaml",
                f"{path}:{mark.line + 1}:{mark.column + 1}" if mark else str(path),
                "Invalid YAML value or UTF-8 encoding",
                "Correct config.yaml and retry.",
                2,
            ) from exc
        paths = config.paths
        for key in ("code_root", "paper_root"):
            target = self.project_dir / getattr(paths, key)
            if not target.is_dir():
                raise StateError(
                    "invalid_path",
                    f"paths.{key}",
                    f"Not a directory: {target}",
                    "Set an existing project directory.",
                    2,
                )
        if (
            paths.main_tex is not None
            and not (self.project_dir / paths.paper_root / paths.main_tex).is_file()
        ):
            raise StateError(
                "invalid_path",
                "paths.main_tex",
                "File does not exist",
                "Set main_tex relative to paper_root or leave it null.",
                2,
            )
        worktree = self.project_dir / paths.worktree_root
        for part in (worktree, *worktree.parents):
            if part.exists() and not part.is_dir():
                raise StateError(
                    "invalid_path",
                    "paths.worktree_root",
                    f"Not a directory: {part}",
                    "Choose a directory path.",
                    2,
                )
        return config
