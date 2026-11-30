import typer

from rebuttalflow.cli.common import Options
from rebuttalflow.cli.publish_cmd import dry_submission
from rebuttalflow.orchestrator.codex_demo import run_demo

app = typer.Typer(help="Run isolated synthetic research rehearsals.")


@app.callback()
def demo() -> None:
    pass


@app.command("claude")
@app.command("codex")
def rehearsal(ctx: typer.Context) -> None:
    """Use an external agent on simulated reviews through verified submission dry-runs.

    Uses a fresh temporary directory unless --project-dir specifies a new path.
    """
    opts: Options = ctx.obj
    source = ctx.find_root().get_parameter_source("project_dir")
    dest = (
        opts.project.workspace.project_dir
        if source and source.name != "DEFAULT"
        else None
    )
    opts.emit(
        run_demo(
            dest,
            opts.dry_run,
            dry_submission,
            lambda msg: typer.echo(msg, err=True),
            adapter="claude_code" if ctx.info_name == "claude" else "codex",
        )
    )
