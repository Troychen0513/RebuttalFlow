import hashlib
import os
from pathlib import Path
from shutil import copyfileobj

from rebuttalflow.controller.artifacts import workspace_file
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.reviews import check_version
from rebuttalflow.controller.task_ctrl import Intent, problem
from rebuttalflow.models.paper import PaperBuild
from rebuttalflow.state.atomic_io import sync_directory
from rebuttalflow.state.research import ResearchChange
from rebuttalflow.state.workspace import Workspace


def checksum(path: Path) -> str:
    with path.open("rb") as f:
        return "sha256:" + hashlib.file_digest(f, "sha256").hexdigest()


def intact(ws: Workspace, b: PaperBuild) -> bool:
    try:
        pdf = workspace_file(ws, f"paper/{b.build_id}/paper.pdf")
        return b.succeeded and pdf.is_file() and checksum(pdf) == b.pdf_sha256
    except (OSError, StateError):
        return False


def record(
    project: Project, build: PaperBuild, outputs: Path, intent: Intent
) -> PaperBuild:
    with project.session(write=True, dry_run=intent.dry) as s:
        check_version(len(s.research.builds), build.version - 1, "paper")
        if not intent.dry:
            root = workspace_file(project.workspace, "paper/" + build.build_id)
            root.mkdir(parents=True, exist_ok=False)
            for name in (
                "paper.pdf",
                "paper.aux",
                "compile.log",
                "changes.pdf",
                "changes.tex",
                "source.diff",
            ):
                src = outputs / name
                if src.is_file() and not src.is_symlink():
                    with src.open("rb") as source, (root / name).open("xb") as dest:
                        copyfileobj(source, dest)
                        dest.flush()
                        os.fsync(dest.fileno())
            sync_directory(root)
            if build.succeeded and not intact(project.workspace, build):
                raise problem("pdf", "Compiled PDF changed before archival", 4)
        project.research(
            s,
            ResearchChange(operation="compile", build=build),
            intent.actor,
            intent.reason,
            dry_run=intent.dry,
        )
        return build
