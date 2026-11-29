import typer

from rebuttalflow.cli.common import Options
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.outer_loop.paper import compile_paper

app = typer.Typer(help="Compile and identify a committed paper revision.")


@app.command("compile")
def compile_cmd(
    ctx: typer.Context,
    diff_base: str | None = None,
    expected_version: int | None = None,
    actor: str = "controller",
    reason: str = "Compile paper",
) -> None:
    o: Options = ctx.obj
    b = compile_paper(
        o.project,
        Intent(actor, reason, o.dry_run),
        diff_base=diff_base,
        expected_version=expected_version,
    )
    o.emit(b)
    if not isinstance(b, dict) and (not b.succeeded or b.diagnostics):
        raise typer.Exit(4)
