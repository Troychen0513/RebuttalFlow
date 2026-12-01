from pathlib import Path

import yaml

from rebuttalflow.controller.artifacts import workspace_file
from rebuttalflow.state.atomic_io import atomic_write
from rebuttalflow.state.experiment import ExperimentChange
from rebuttalflow.state.snapshot import Projection
from rebuttalflow.state.workspace import Workspace


def write(
    ws: Workspace, relative: str, text: str, *, missing_only: bool = False
) -> Path:
    path = workspace_file(ws, relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not missing_only or not path.exists():
        atomic_write(path, text)
    return path


def project_files(
    ws: Workspace, state: Projection, change: ExperimentChange | None = None
) -> None:
    tasks = [change.task] if change else state.tasks.items.values()
    for task in tasks:
        root = f"tasks/{task.task_id}/"
        if change is None or change.operation in {
            "create",
            "edit",
            "validate",
            "approve",
            "revise",
        }:
            write(
                ws,
                root + "task_spec.yaml",
                yaml.safe_dump(task.file_spec().model_dump(mode="json")),
                missing_only=change is None,
            )
            if task.changelog:
                write(ws, root + "changelog.md", "\n".join(task.changelog) + "\n")
        if task.protocol_hash:
            write(
                ws,
                root + f"protocol_v{task.protocol_version}.yaml",
                yaml.safe_dump(task.file_spec().model_dump(mode="json")),
                missing_only=True,
            )
    runs = [change.run] if change else state.runs.items.values()
    for run in runs:
        if run and run.finished_at:
            write(
                ws,
                f"runs/{run.run_id}/manifest.json",
                run.model_dump_json(indent=2) + "\n",
                missing_only=True,
            )
    dispatches = [change.dispatch] if change else state.dispatches.items.values()
    for d in dispatches:
        if d:
            write(
                ws,
                f"dispatches/{d.dispatch_id}/manifest.json",
                d.model_dump_json(indent=2) + "\n",
                missing_only=True,
            )
