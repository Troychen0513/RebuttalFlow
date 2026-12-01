from pathlib import Path
from typing import Annotated

import typer

from rebuttalflow.cli.common import Options
from rebuttalflow.cli.onboarding import Client, setup
from rebuttalflow.controller.next_actions import compute_next_actions
from rebuttalflow.controller.plan import Proposal, propose_plan
from rebuttalflow.controller.project import Project
from rebuttalflow.mcp.server import serve
from rebuttalflow.outer_loop.drafting.export import export_replies
from rebuttalflow.outer_loop.ingestion import fetch
from rebuttalflow.outer_loop.ingestion.text import TextReviews

mcp = typer.Typer()


@mcp.command("serve")
def server(ctx: typer.Context, project_dir: Path | None = None) -> None:
    """Serve only the twelve workspace tools on standard input/output."""
    o: Options = ctx.obj
    serve(Project(project_dir) if project_dir else o.project, dry_run=o.dry_run)


def configure(ctx: typer.Context, client: Client, write: bool = False) -> None:
    """Print client setup (or install in this project with --write)."""
    o: Options = ctx.obj
    result = setup(o.project.workspace.project_dir, client, write and not o.dry_run)
    if o.json:
        o.emit(result)
    else:
        typer.echo(f"{result['config']}\n{result['snippet']}\nSkill: {result['skill']}")


def next_cmd(ctx: typer.Context) -> None:
    o: Options = ctx.obj
    with o.project.session(dry_run=o.dry_run) as s:
        o.emit(compute_next_actions(s))


def import_text(ctx: typer.Context, file: Path) -> None:
    """Import a complete local document; use # R1, # R2 headings for multiple reviewers."""
    o: Options = ctx.obj
    source = TextReviews(file)
    if not o.project.workspace.root.exists():
        preview = source.fetch(None)
        if o.dry_run:
            o.emit({"official_reviews": len(preview.reviews), "dry_run": True})
            return
        o.project.init()
    o.emit(fetch(o.project, source, dry_run=o.dry_run))


def plan_proposal(ctx: typer.Context, file: Annotated[Path, typer.Option()]) -> None:
    o: Options = ctx.obj
    o.emit(
        propose_plan(
            o.project,
            Proposal.model_validate_json(file.read_bytes()),
            dry_run=o.dry_run,
        )
    )


def export(
    ctx: typer.Context, output: Path | None = None, allow_stale: bool = False
) -> None:
    o: Options = ctx.obj
    o.emit(
        export_replies(o.project, output, allow_stale=allow_stale, dry_run=o.dry_run)
    )
