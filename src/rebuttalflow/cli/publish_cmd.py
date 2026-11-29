"""Only this CLI boundary wires the deterministic checker to the isolated writer."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import typer

from rebuttalflow.cli.common import Options
from rebuttalflow.controller.approval_ctrl import Approvals, gate
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.outer_loop.linters import check
from rebuttalflow.publisher.verifier import submit

approvals = typer.Typer(help="Issue human approvals for exact response and PDF bytes.")


def dry_submission(project: Project, approval: str) -> dict[str, Any]:
    return submit(Approvals(project, check), approval)


@approvals.command()
def create(
    ctx: typer.Context,
    block: str = typer.Option(...),
    actor: str = typer.Option(...),
    reason: str = typer.Option(...),
    ttl_minutes: int = typer.Option(60, min=1, max=1440),
) -> None:
    opts: Options = ctx.obj
    opts.emit(
        Approvals(opts.project, check).create(
            block, actor, reason, ttl_minutes, dry_run=opts.dry_run
        )
    )


def submit_cmd(
    ctx: typer.Context,
    approval: str = typer.Option(...),
    dry_run: bool = False,
    live: bool = False,
) -> None:
    """Preview by default. --live requires a human terminal and isolated credential environment."""
    opts: Options = ctx.obj
    if dry_run or opts.dry_run or not live:
        opts.emit(dry_submission(opts.project, approval))
        return
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise gate("Live publication requires a separate human terminal")
    # Isolated interpreter; the submission workspace is never the import directory.
    proc = subprocess.run(
        [
            sys.executable,
            "-I",
            "-m",
            "rebuttalflow.cli.publish_cmd",
            str(opts.project.workspace.project_dir),
            approval,
        ],
        cwd="/",
        env={key: os.environ[key] for key in ("HOME", "LANG") if key in os.environ},
        check=False,
    )
    raise typer.Exit(proc.returncode)


def human_process(project_dir: str, aid: str) -> None:
    from rebuttalflow.publisher.transport import credential, send

    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise gate("Publisher requires a human terminal")
    ctrl = Approvals(Project(Path(project_dir)), check)
    with ctrl.project.session() as s:
        reviewed = ctrl.verify(s, aid, dry_run=False)
    print(
        json.dumps(reviewed.model_dump(mode="json"), indent=2, ensure_ascii=True),
        file=sys.stderr,
    )
    print(
        "Verify target, content and PDF. Type the complete approval ID to post: ",
        file=sys.stderr,
        end="",
        flush=True,
    )
    if sys.stdin.readline().strip() != aid:
        raise gate("Human confirmation missing; no request sent")
    token = credential()
    result = submit(ctrl, aid, lambda payload: send(token, payload), confirmed=reviewed)
    print(json.dumps(result, default=str, ensure_ascii=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Human-only isolated Publisher entry point"
    )
    parser.add_argument("project_dir")
    parser.add_argument("approval")
    parsed = parser.parse_args()
    try:
        human_process(parsed.project_dir, parsed.approval)
    except StateError as error:
        print(json.dumps({"error": error.diagnostic()}), file=sys.stderr)
        raise SystemExit(error.exit_code) from None
