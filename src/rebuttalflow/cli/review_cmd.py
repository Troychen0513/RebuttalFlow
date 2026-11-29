from pathlib import Path

import typer

from rebuttalflow.cli.common import Options
from rebuttalflow.controller.reviews import Reviews
from rebuttalflow.outer_loop.drafting import show_review
from rebuttalflow.outer_loop.ingestion import (
    LocalJsonReviewSource,
    OpenReviewReadOnlyClient,
    fetch,
)
from rebuttalflow.outer_loop.ingestion.author import AuthorReviewSource, forum_id

app = typer.Typer(help="Sync author-visible, public or local review snapshots.")


@app.command()
def sync(
    ctx: typer.Context,
    forum: str,
    review_invitation: str | None = None,
    flag_affected: bool = False,
) -> None:
    """Fetch a forum URL directly using your author login in a personal terminal."""
    opts: Options = ctx.obj
    opts.emit(
        fetch(
            opts.project,
            AuthorReviewSource(review_invitation),
            forum_id=forum_id(forum),
            flag=flag_affected,
            dry_run=opts.dry_run,
            reason="Sync author-visible forum",
        )
    )


@app.command("fetch")
@app.command(
    "poll",
    help="Poll once for changed discussion notes; unchanged snapshots emit no notifications.",
)
def fetch_cmd(
    ctx: typer.Context,
    local: Path | None = None,
    review_invitation: str | None = None,
    flag_affected: bool = False,
    actor: str = "controller",
    reason: str = "Fetch complete forum",
) -> None:
    opts: Options = ctx.obj
    source = (
        LocalJsonReviewSource(local)
        if local
        else OpenReviewReadOnlyClient(
            str(opts.project.validate_config().openreview.api_base), review_invitation
        )
    )
    opts.emit(
        fetch(
            opts.project,
            source,
            flag=flag_affected,
            actor=actor,
            reason=reason,
            dry_run=opts.dry_run,
        )
    )


@app.command()
def diff(
    ctx: typer.Context,
    flag_affected: bool = False,
    actor: str = "controller",
    reason: str = "Review note changed",
) -> None:
    opts: Options = ctx.obj
    opts.emit(
        Reviews(opts.project).difference(
            flag=flag_affected, actor=actor, reason=reason, dry_run=opts.dry_run
        )
    )


@app.command()
def show(ctx: typer.Context, note_id: str | None = typer.Argument(None)) -> None:
    opts: Options = ctx.obj
    opts.emit(show_review(opts.project, note_id, dry_run=opts.dry_run))
