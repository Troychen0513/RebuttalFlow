import json
import sys
from pathlib import Path
from typing import Literal

import typer

from rebuttalflow.cli.common import Options
from rebuttalflow.cli.publish_cmd import dry_submission
from rebuttalflow.controller.reviews import Reviews
from rebuttalflow.orchestrator.author_forum import pause, run_author_forum
from rebuttalflow.outer_loop.drafting import show_review
from rebuttalflow.outer_loop.ingestion import (
    LocalJsonReviewSource,
    OpenReviewReadOnlyClient,
    fetch,
)
from rebuttalflow.outer_loop.ingestion.author import AuthorReviewSource, forum_id

app = typer.Typer(help="Sync author-visible, public or local review snapshots.")


def require_terminal() -> None:
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise pause("Human review requires your personal interactive terminal")


def human_confirm(question: str, contents: object) -> None:
    require_terminal()
    typer.echo(json.dumps(contents, ensure_ascii=True, indent=2), err=True)
    if not typer.confirm(question, default=False, err=True):
        raise pause("Not authorized; stopped at the human review gate")


@app.command("claude")
@app.command("codex")
def author_review_cmd(
    ctx: typer.Context,
    forum: str,
    actor: str = typer.Option(
        ..., help="Your named human identity, e.g. human:author."
    ),
    review_invitation: str | None = None,
) -> None:
    """Read official reviews with your author login; plan, draft and critique. Never post."""
    opts: Options = ctx.obj
    adapter: Literal["claude_code", "codex"] = (
        "claude_code" if ctx.info_name == "claude" else "codex"
    )
    fid = forum_id(forum)
    if opts.dry_run:
        opts.emit(
            {
                "forum": fid,
                "adapter": adapter,
                "dry_run": True,
                "network_accessed": False,
                "roles": ["planner", "author", "critic"],
                "experiments": "design only",
                "latex": False,
                "submit": "dry-run only",
            }
        )
        return
    require_terminal()
    opts.emit(
        run_author_forum(
            opts.project,
            fid,
            actor,
            lambda: fetch(
                opts.project,
                AuthorReviewSource(review_invitation),
                forum_id=fid,
                reason="Author login, read only",
            ),
            human_confirm,
            dry_submission,
            adapter=adapter,
        )
    )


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
