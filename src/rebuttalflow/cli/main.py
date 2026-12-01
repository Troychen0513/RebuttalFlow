import json
from datetime import date
from pathlib import Path
from typing import Annotated

import typer
from pydantic_core import to_jsonable_python

from rebuttalflow.cli.onboarding import Client
from rebuttalflow.cli.onboarding import setup as install
from rebuttalflow.controller.project import Project
from rebuttalflow.mcp.server import serve
from rebuttalflow.models.metric import Direction
from rebuttalflow.models.workspace import PRESETS, Venue, WorkspaceConfig
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.drafting.export import Format, export_replies
from rebuttalflow.outer_loop.ingestion.text import import_reviews
from rebuttalflow.outer_loop.recon.store import recon as collect_refs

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
    "ui",
    "share",
    "feedback",
    "redteam",
):
    app.command(name=name, hidden=name in {"feedback", "redteam"})(pending)

metric = typer.Typer(no_args_is_help=True)
app.add_typer(metric, name="metric", help="Bind and refresh local experiment outputs.")


@metric.command("bind")
def metric_bind(
    ctx: typer.Context,
    metric_id: str,
    file: Path,
    issue: Annotated[list[str] | None, typer.Option("--issue")] = None,
    direction: Direction = "supports",
    title: str | None = None,
) -> None:
    emit(
        WorkspaceTools(ctx.obj).bind_metric(
            metric_id, str(file), issue or [], title, direction
        )
    )


@metric.command("sync")
def metric_sync(ctx: typer.Context) -> None:
    emit(WorkspaceTools(ctx.obj).sync_metrics())


@metric.command("list")
def metric_list(ctx: typer.Context) -> None:
    emit(ctx.obj.read().metrics)


@app.command("check")
def preflight(
    ctx: typer.Context,
    target: str | None = None,
    json_output: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Check exact length, anonymity, syntax, drift and coverage."""
    result = WorkspaceTools(ctx.obj).check_preflight(target)
    if json_output:
        emit(result)
    else:
        typer.echo("PASS" if result["passed"] else "FAIL")
        for f in result["findings"]:
            typer.echo(f"{f['target']}: {f['code']}: {f['message']}")
    if not result["passed"]:
        raise typer.Exit(1)


@app.command("export")
def export(
    ctx: typer.Context,
    out: Path = Path("rebuttal-export"),
    format: Format = "openreview",
) -> None:
    """Export checked replies to a new directory; never submit online."""
    emit(export_replies(ctx.obj, ctx.obj.workspace.project_dir / out, format))


@app.command("squeeze-check", hidden=True)
def squeeze_check(
    ctx: typer.Context, target: str, candidate: Path | None = None
) -> None:
    t = WorkspaceTools(ctx.obj)
    result = t.check_preflight(
        target,
        candidate.read_text()
        if candidate
        else t.get_context("draft", target).template_text,
    )
    emit(result)
    if not result["passed"]:
        raise typer.Exit(1)


recon = typer.Typer(no_args_is_help=True)
app.add_typer(recon, name="recon", help="Find public metadata for missing references.")


@recon.command("run")
def recon_run(
    ctx: typer.Context, offline: bool = False, submission_date: str | None = None
) -> None:
    emit(
        collect_refs(
            ctx.obj,
            None,
            {},
            not offline,
            date.fromisoformat(submission_date) if submission_date else None,
        )
    )


@recon.command("list")
def recon_list(ctx: typer.Context) -> None:
    emit(ctx.obj.read().refs)


@recon.command("add")
def recon_add(
    ctx: typer.Context,
    title: str,
    issue: Annotated[list[str] | None, typer.Option("--issue")] = None,
) -> None:
    emit(collect_refs(ctx.obj, [title], {title: issue or []}, False))
