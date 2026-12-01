import json
from pathlib import Path
from typing import Annotated

import typer
from pydantic_core import to_jsonable_python

from rebuttalflow.cli.onboarding import Client
from rebuttalflow.cli.onboarding import setup as install
from rebuttalflow.controller.project import Project
from rebuttalflow.mcp.server import serve
from rebuttalflow.models.workspace import PRESETS, Venue, WorkspaceConfig
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.ingestion.text import import_reviews

app = typer.Typer(no_args_is_help=True, pretty_exceptions_enable=False)
state = typer.Typer()
app.add_typer(state, name="state", hidden=True)


@app.callback()
def main(ctx: typer.Context, project_dir: Path = Path(".")) -> None:
    ctx.obj = Project(project_dir)


@app.command()
def init(
    ctx: typer.Context,
    reviews: Annotated[Path | None, typer.Argument()] = None,
    pdf: str | None = None,
    venue: Venue = "custom",
    rating_scale: int = 10,
) -> None:
    """Create a workspace from frozen local inputs."""
    p: Project = ctx.obj
    cfg = WorkspaceConfig.model_validate(
        {
            "project_name": p.workspace.project_dir.name,
            "venue": venue,
            "char_limit": PRESETS[venue],
            "common_char_limit": PRESETS[venue],
            "frozen_pdf_path": pdf,
            "rating_scale": rating_scale,
        }
    )
    p.init(
        cfg,
        import_reviews(p.workspace.project_dir / reviews, rating_scale)
        if reviews
        else None,
    )
    typer.echo(str(p.workspace.root))


@state.command()
def rebuild(ctx: typer.Context) -> None:
    """Restore projections from the append-only history."""
    typer.echo(f"Replayed {ctx.obj.rebuild().event_count} events")


def emit(value: object) -> None:
    typer.echo(
        value
        if isinstance(value, str)
        else json.dumps(to_jsonable_python(value), ensure_ascii=False, indent=2)
    )


@app.command()
def setup(
    ctx: typer.Context, client: Annotated[Client, typer.Argument()], write: bool = False
) -> None:
    """Preview or install a project-local MCP configuration and thin skill."""
    emit(install(ctx.obj.workspace.project_dir, client, write))


@app.command()
def brief(
    ctx: typer.Context,
    reviewer: str | None = None,
    json_output: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Restore a compact snapshot of this rebuttal."""
    emit(
        WorkspaceTools(ctx.obj).rebuttal_brief(
            reviewer, "json" if json_output else "markdown"
        )
    )


@app.command("map")
def show_map(
    ctx: typer.Context, json_output: Annotated[bool, typer.Option("--json")] = False
) -> None:
    """Rank shared experiments, PDF anchors, citations and limitations."""
    result = WorkspaceTools(ctx.obj).get_battle_map()
    if json_output:
        emit(result)
    else:
        for key, rows in result.items():
            typer.echo(
                key
                + ": "
                + (", ".join(f"{r['group']} ({r['roi_score']})" for r in rows) or "-")
            )


mcp = typer.Typer()
app.add_typer(mcp, name="mcp", hidden=True)


@mcp.command("serve")
def mcp_serve(ctx: typer.Context) -> None:
    serve(ctx.obj)


def pending() -> None:
    """Reserved v0.3 interface."""
    raise typer.BadParameter("Not implemented in this phase")


for name in (
    "recon",
    "metric",
    "check",
    "export",
    "ui",
    "share",
    "feedback",
    "redteam",
):
    app.command(name=name, hidden=name in {"feedback", "redteam"})(pending)
