from pathlib import Path
from typing import Annotated

import typer

from rebuttalflow.controller.project import Project
from rebuttalflow.models.workspace import PRESETS, Venue, WorkspaceConfig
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


def pending() -> None:
    """Reserved v0.3 interface."""
    raise typer.BadParameter("Not implemented in this phase")


for name in (
    "setup",
    "brief",
    "recon",
    "map",
    "metric",
    "check",
    "export",
    "ui",
    "share",
    "feedback",
    "redteam",
):
    app.command(name=name, hidden=name in {"feedback", "redteam"})(pending)
