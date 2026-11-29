from pathlib import Path

import typer

from rebuttalflow.cli.common import Options
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.orchestrator.workflow import WorkflowRunner

app = typer.Typer(help="Advance the external research workflow to its next human gate.")


@app.command()
def status(ctx: typer.Context) -> None:
    o: Options = ctx.obj
    with o.project.session(dry_run=o.dry_run) as s:
        o.emit(s.research.workflow)


@app.command()
def run(
    ctx: typer.Context,
    local: Path | None = None,
    with_repair: bool = False,
    response_only: bool = typer.Option(
        False, "--response-only", help="Draft a reply without compiling a manuscript."
    ),
    expected_version: int | None = None,
    actor: str = "controller",
    reason: str = "Start local workflow",
) -> None:
    o: Options = ctx.obj
    o.emit(
        WorkflowRunner(o.project, Intent(actor, reason, o.dry_run)).execute(
            local=local,
            expected_version=expected_version,
            with_repair=with_repair,
            response_only=response_only,
        )
    )


@app.command()
def resume(
    ctx: typer.Context,
    expected_version: int | None = None,
    actor: str = "controller",
    reason: str = "Resume local workflow",
) -> None:
    o: Options = ctx.obj
    o.emit(
        WorkflowRunner(o.project, Intent(actor, reason, o.dry_run)).execute(
            resume=True, expected_version=expected_version
        )
    )
