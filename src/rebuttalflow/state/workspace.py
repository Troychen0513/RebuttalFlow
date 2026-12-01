from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError

from rebuttalflow.models.workspace import WorkspaceConfig
from rebuttalflow.state.atomic_io import atomic_write
from rebuttalflow.state.errors import StateError, invalid_schema

DIRECTORIES = ("state", "reviews", "refs", "metrics", "drafts", "feedback")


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

    def scaffold(self, config: WorkspaceConfig) -> None:
        self.root.mkdir(mode=0o700)
        for name in DIRECTORIES:
            (self.root / name).mkdir()
        atomic_write(
            self.root / "config.yaml",
            yaml.safe_dump(config.model_dump(mode="json"), sort_keys=False),
        )
        atomic_write(self.root / ".gitignore", "state/.lock\n*.tmp\n")

    def config(self) -> WorkspaceConfig:
        path = self.root / "config.yaml"
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("schema_version") != "2.0":
                raise StateError(
                    "legacy_workspace",
                    str(path),
                    "Not a v2 workspace (v0.2 and earlier cannot be replayed)",
                    "Preserve this directory and init a new workspace from your original reviews.",
                )
            return WorkspaceConfig.model_validate(data)
        except ValidationError as exc:
            raise invalid_schema(exc, str(path)) from exc
        except (ValueError, yaml.YAMLError) as exc:
            raise StateError(
                "invalid_yaml", str(path), "Invalid config", "Repair config.yaml."
            ) from exc


def input_path(root: Path, name: str) -> Path:
    path = (root / name).resolve(strict=True)
    if (
        not path.is_relative_to(root)
        or path.is_relative_to(root / ".rebuttal")
        or not path.is_file()
    ):
        raise ValueError(
            "Expected a regular input file inside the project, outside .rebuttal"
        )
    return path
