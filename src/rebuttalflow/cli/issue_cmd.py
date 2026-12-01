from pathlib import Path
from typing import Annotated

import typer

from rebuttalflow.cli.common import Options, Required
from rebuttalflow.controller.issue_ctrl import Issues
from rebuttalflow.controller.reviews import Reviews
from rebuttalflow.outer_loop.drafting import export_issue
from rebuttalflow.outer_loop.triage import load_triage

app = typer.Typer(help="Inspect issues and record version-checked changes.")


@app.command("list")
def list_issues(
    ctx: typer.Context,
    status: str | None = None,
    issue_type: Annotated[str | None, typer.Option("--type")] = None,
    cluster: str | None = None,
    reviewer: str | None = None,
    disposition: str | None = None,
    stale: bool | None = None,
) -> None:
    opts: Options = ctx.obj
    opts.emit(
        [
            export_issue(i)
            for i in Issues(opts.project).list(
                status=status,
                issue_type=issue_type,
                cluster=cluster,
                reviewer=reviewer,
                disposition=disposition,
                stale=stale,
                dry_run=opts.dry_run,
            )
        ]
    )


@app.command()
def show(ctx: typer.Context, issue_id: str) -> None:
    opts: Options = ctx.obj
    opts.emit(export_issue(Issues(opts.project).show(issue_id, dry_run=opts.dry_run)))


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
        export_issue(
            Issues(opts.project).create(
                data, actor=actor, reason=reason, dry_run=opts.dry_run
            )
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
        export_issue(
            Issues(opts.project).transition(
                issue_id,
                to,
                expected_version=expected_version,
                actor=actor,
                reason=reason,
                dry_run=opts.dry_run,
            )
        )
    )


@app.command()
def triage(
    ctx: typer.Context,
    file: Annotated[Path, typer.Option()],
    actor: Required,
    reason: Required,
) -> None:
    opts: Options = ctx.obj
    opts.emit(
        [
            export_issue(i)
            for i in Reviews(opts.project).triage(
                load_triage(file), actor, reason, dry_run=opts.dry_run
            )
        ]
    )


@app.command()
def confirm(
    ctx: typer.Context,
    issue_id: str,
    expected_version: Annotated[int, typer.Option(min=1)],
    actor: Required,
    reason: Required,
) -> None:
    opts: Options = ctx.obj
    opts.emit(
        export_issue(
            Reviews(opts.project).confirm(
                issue_id, expected_version, actor, reason, dry_run=opts.dry_run
            )
        )
    )
