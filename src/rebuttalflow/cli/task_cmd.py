from pathlib import Path
from typing import Annotated

import typer

from rebuttalflow.cli.common import Options
from rebuttalflow.controller.task_ctrl import Intent, Tasks, load_spec
from rebuttalflow.inner_loop.digest import morning_digest
from rebuttalflow.orchestrator.dispatcher import agent_list
from rebuttalflow.orchestrator.task_flow import TaskFlow

app = typer.Typer(help="Manage approved local experiments.")
agents = typer.Typer()
Required = Annotated[str, typer.Option()]
Version = Annotated[int, typer.Option(min=1)]


@agents.command("list")
def list_agents(ctx: typer.Context) -> None:
    opts: Options = ctx.obj
    opts.emit(
        agent_list(opts.project.validate_config(), opts.project.workspace.project_dir)
    )


@app.command()
def create(
    ctx: typer.Context,
    issue_id: str,
    actor: Required,
    reason: Required,
    file: Annotated[Path | None, typer.Option("--file", "--spec")] = None,
) -> None:
    """Register a TaskSpec YAML draft linked to an existing issue."""
    opts: Options = ctx.obj
    opts.emit(
        Tasks(opts.project).create(
            issue_id,
            load_spec(file) if file else None,
            Intent(actor, reason, opts.dry_run),
        )
    )


@app.command()
def show(ctx: typer.Context, task_id: str) -> None:
    opts: Options = ctx.obj
    opts.emit(Tasks(opts.project).get(task_id, dry=opts.dry_run))


@app.command()
def validate(ctx: typer.Context, task_id: str) -> None:
    opts: Options = ctx.obj
    flow = TaskFlow(opts.project)
    opts.emit(flow.validate(flow.tasks.get(task_id, dry=opts.dry_run)))


@app.command()
def approve(
    ctx: typer.Context,
    task_id: str,
    expected_version: Version,
    actor: Required,
    reason: Required,
) -> None:
    opts: Options = ctx.obj
    flow = TaskFlow(opts.project)
    t = flow.tasks.get(task_id, expected_version, dry=opts.dry_run)
    opts.emit(flow.approve(t, Intent(actor, reason, opts.dry_run)))


@app.command()
def revise(
    ctx: typer.Context,
    task_id: str,
    file: Annotated[Path, typer.Option()],
    expected_version: Version,
    actor: Required,
    reason: Required,
) -> None:
    opts: Options = ctx.obj
    tasks = Tasks(opts.project)
    opts.emit(
        tasks.revise(
            tasks.get(task_id, expected_version, dry=opts.dry_run),
            load_spec(file),
            Intent(actor, reason, opts.dry_run),
        )
    )


@app.command()
def dispatch(
    ctx: typer.Context,
    task_id: str,
    expected_version: Version,
    actor: Required,
    reason: Required,
) -> None:
    opts: Options = ctx.obj
    flow = TaskFlow(opts.project)
    record = flow.dispatch(
        flow.tasks.get(task_id, expected_version, dry=opts.dry_run),
        Intent(actor, reason, opts.dry_run),
    )
    opts.emit(record)
    if not isinstance(record, dict) and record.status != "succeeded":
        raise typer.Exit(5 if record.status == "rejected_by_guard" else 1)


@app.command()
def run(
    ctx: typer.Context,
    task_id: str,
    expected_version: Version,
    actor: Required,
    reason: Required,
    with_repair: bool = False,
    wait_seconds: Annotated[
        float,
        typer.Option(min=0, help="Wait up to this long for FIFO and GPU admission."),
    ] = 0,
) -> None:
    opts: Options = ctx.obj
    flow = TaskFlow(opts.project)
    result = flow.run(
        flow.tasks.get(task_id, expected_version, dry=opts.dry_run),
        Intent(actor, reason, opts.dry_run),
        with_repair=with_repair,
        wait_seconds=wait_seconds,
    )
    opts.emit(result)
    if not isinstance(result, dict) and result.status != "succeeded":
        raise typer.Exit(5 if result.status == "needs_human_review" else 1)


@app.command()
def stop(
    ctx: typer.Context,
    task_id: str,
    expected_version: Version,
    actor: Required,
    reason: Required,
) -> None:
    opts: Options = ctx.obj
    tasks = Tasks(opts.project)
    opts.emit(
        tasks.stop(
            tasks.get(task_id, expected_version, dry=opts.dry_run),
            Intent(actor, reason, opts.dry_run),
        )
    )


def digest_cmd(ctx: typer.Context) -> None:
    opts: Options = ctx.obj
    opts.emit(morning_digest(opts.project, dry=opts.dry_run))
