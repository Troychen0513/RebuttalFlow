import json
from datetime import date
from difflib import unified_diff
from pathlib import Path
from typing import Annotated, Any

import typer
from pydantic_core import to_jsonable_python
from typer._click.core import Context
from typer.core import TyperGroup

from rebuttalflow.cli.inspector import run as serve_ui
from rebuttalflow.cli.onboarding import Client
from rebuttalflow.cli.onboarding import setup as install
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.mcp.server import serve
from rebuttalflow.models.metric import Direction
from rebuttalflow.models.workspace import PRESETS, Venue, WorkspaceConfig
from rebuttalflow.orchestrator.blind import Agent, run_blind
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.drafting.export import Format, export_replies
from rebuttalflow.outer_loop.drafting.share_html import share as share_pack
from rebuttalflow.outer_loop.ingestion.text import import_reviews
from rebuttalflow.outer_loop.recon.store import recon as collect_refs


class CommandGroup(TyperGroup):
    def invoke(self, ctx: Context) -> Any:
        try:
            return super().invoke(ctx)
        except (OSError, ValueError, StateError) as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(
                exc.exit_code if isinstance(exc, StateError) else 2
            ) from exc


app = typer.Typer(
    cls=CommandGroup, no_args_is_help=True, pretty_exceptions_enable=False
)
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


@state.command("draft-diff")
def draft_diff(
    ctx: typer.Context,
    target: str,
    from_version: Annotated[int | None, typer.Option(min=0)] = None,
    to_version: Annotated[int | None, typer.Option(min=1)] = None,
    json_output: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Compare two saved versions of one rendered reply."""
    p: Project = ctx.obj
    drafts = {draft.version: draft for draft in p.draft_history(target)}
    end = to_version if to_version is not None else max(drafts)
    start = (
        from_version
        if from_version is not None
        else max((version for version in drafts if version < end), default=0)
    )
    if end not in drafts:
        raise ValueError(f"Unknown draft version: {end}")
    if start and start not in drafts:
        raise ValueError(f"Unknown draft version: {start}")
    if start >= end:
        raise ValueError("--from-version must precede --to-version")
    before, after = drafts.get(start), drafts[end]
    old = before.rendered_text if before else ""
    new = after.rendered_text
    diff = "\n".join(
        unified_diff(
            old.split("\n") if old else [],
            new.split("\n") if new else [],
            fromfile=f"{target}@{start}",
            tofile=f"{target}@{end}",
            lineterm="",
        )
    )
    if json_output:
        emit(
            {
                "target": target,
                "from_version": start,
                "from_char_count": before.char_count if before else 0,
                "to_version": end,
                "to_char_count": after.char_count,
                "diff": diff,
            }
        )
    else:
        typer.echo(
            diff or f"No text changed in {target} from version {start} to {end}."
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


@app.command("ui")
def ui(ctx: typer.Context, port: int = 0, enable_agent_bridge: bool = False) -> None:
    """Open the loopback review desk."""
    serve_ui(ctx.obj, port, enable_agent_bridge)


@app.command()
def share(ctx: typer.Context, out: Path = Path("review-pack.html")) -> None:
    """Export an offline advisor pack. See also: feedback, redteam."""
    path = ctx.obj.workspace.project_dir / out
    share_pack(ctx.obj, path)
    typer.echo(str(path))


feedback = typer.Typer(no_args_is_help=True)
redteam = typer.Typer(no_args_is_help=True)
app.add_typer(feedback, name="feedback", hidden=True)
app.add_typer(redteam, name="redteam", hidden=True)


@feedback.command("import")
def import_feedback(ctx: typer.Context, file: Path) -> None:
    data = json.loads(file.read_bytes())
    emit(
        WorkspaceTools(ctx.obj).manage_feedback(
            "import", {"comments": data} if isinstance(data, list) else data
        )
    )


@feedback.command("list")
def feedback_list(ctx: typer.Context) -> None:
    emit(WorkspaceTools(ctx.obj).manage_feedback())


@feedback.command("resolve")
def feedback_resolve(ctx: typer.Context, comment_id: str) -> None:
    emit(WorkspaceTools(ctx.obj).manage_feedback("resolve", {"comment_id": comment_id}))


@redteam.command("prepare")
def prepare(ctx: typer.Context, persona: str = "ac", out: Path | None = None) -> None:
    p: Project = ctx.obj
    data = WorkspaceTools(p).manage_feedback("prepare_redteam", {"persona": persona})
    dest = out or Path("redteam-" + persona.replace(":", "-") + ".json")
    dest = p.workspace.project_dir / dest
    if dest.resolve().is_relative_to(p.workspace.root):
        raise ValueError("Choose a packet path outside .rebuttal")
    with dest.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    typer.echo(str(dest))


@redteam.command("run")
def redteam_run(
    ctx: typer.Context, agent: Annotated[Agent, typer.Option()], persona: str = "ac"
) -> None:
    emit(run_blind(ctx.obj, persona, agent))
