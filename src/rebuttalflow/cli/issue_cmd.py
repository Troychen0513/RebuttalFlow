from typing import Annotated

import typer

from rebuttalflow.cli.common import Options
from rebuttalflow.controller.issue_ctrl import Issues

app = typer.Typer(help="Inspect issues and record version-checked changes.")
Required = Annotated[str, typer.Option()]


@app.command("list")
def list_issues(
    ctx: typer.Context,
    status: str | None = None,
    issue_type: Annotated[str | None, typer.Option("--type")] = None,
    cluster: str | None = None,
    reviewer: str | None = None,
) -> None:
    opts: Options = ctx.obj
    opts.emit(
        Issues(opts.project).list(
            status=status,
            issue_type=issue_type,
            cluster=cluster,
            reviewer=reviewer,
            dry_run=opts.dry_run,
        )
    )


@app.command()
def show(ctx: typer.Context, issue_id: str) -> None:
    opts: Options = ctx.obj
    opts.emit(Issues(opts.project).show(issue_id, dry_run=opts.dry_run))


@app.command()
def create(
    ctx: typer.Context,
    issue_id: Annotated[str, typer.Option("--id")],
    review_id: Required,
    source_note_id: Required,
    original_quote: Required,
    summary: Required,
    concern: Required,
    issue_type: Annotated[str, typer.Option("--type")],
    actor: Required,
    reason: Required,
    priority: str = "medium",
    cluster: str | None = None,
) -> None:
    """Create a new issue from a verbatim review quote."""
    opts: Options = ctx.obj
    data = {
        "id": issue_id,
        "review_id": review_id,
        "source_note_id": source_note_id,
        "original_quote": original_quote,
        "summary": summary,
        "concern": concern,
        "type": issue_type,
        "priority": priority,
        "cluster": cluster,
    }
    opts.emit(
        Issues(opts.project).create(
            data, actor=actor, reason=reason, dry_run=opts.dry_run
        )
    )


@app.command()
def transition(
    ctx: typer.Context,
    issue_id: str,
    to: Required,
    expected_version: Annotated[
        int, typer.Option(min=1, help="Version returned by issue show.")
    ],
    actor: Required,
    reason: Required,
) -> None:
    """Record a legal transition, provided the issue version still matches."""
    opts: Options = ctx.obj
    opts.emit(
        Issues(opts.project).transition(
            issue_id,
            to,
            expected_version=expected_version,
            actor=actor,
            reason=reason,
            dry_run=opts.dry_run,
        )
    )
