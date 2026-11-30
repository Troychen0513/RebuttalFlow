from pathlib import Path
from typing import Annotated

import typer

from rebuttalflow.cli.common import Options
from rebuttalflow.controller.project import StateError
from rebuttalflow.controller.responses import Responses
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.orchestrator.review_flow import review_block
from rebuttalflow.outer_loop.drafting import context, load_draft
from rebuttalflow.outer_loop.linters import audit, preview
from rebuttalflow.outer_loop.linters.response_evidence import (
    audit_existing,
    render_evidence_audit,
)

app = typer.Typer(
    help="Export author context or register an external response proposal."
)


@app.command()
def generate(
    ctx: typer.Context,
    file: Path | None = None,
    expected_version: int | None = None,
    actor: str | None = None,
    reason: str | None = None,
) -> None:
    """Without --file, export read-only context. With --file, register text and mappings."""
    opts: Options = ctx.obj
    if file is None:
        if any(v is not None for v in (expected_version, actor, reason)):
            raise StateError(
                "invalid_argument",
                "--file",
                "No draft proposal specified",
                "Provide --file or omit mutation flags to export context.",
                2,
            )
        opts.emit(context(opts.project, dry_run=opts.dry_run))
    else:
        if expected_version is None or not actor or not reason:
            raise StateError(
                "invalid_argument",
                "draft.generate",
                "Missing mutation flags",
                "Supply --expected-version (0 for new), --actor and --reason.",
                2,
            )
        opts.emit(
            Responses(opts.project).register(
                load_draft(file), expected_version, actor, reason, dry_run=opts.dry_run
            )
        )


@app.command("audit")
def audit_cmd(
    ctx: typer.Context,
    actor: str = "controller",
    reason: str = "Run deterministic audit",
) -> None:
    opts: Options = ctx.obj
    report = audit(opts.project, actor=actor, reason=reason, dry_run=opts.dry_run)
    opts.emit({"passed": report.passed, **report.model_dump()})
    if not report.passed:
        raise typer.Exit(4)


@app.command("evidence-audit")
def evidence_audit(
    ctx: typer.Context,
    reviews: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    results: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    draft: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
) -> None:
    """Check annotated draft claims against existing local results without a workspace."""
    opts: Options = ctx.obj
    report = audit_existing(reviews, results, draft)
    if opts.json:
        opts.emit(report.model_dump(mode="json"))
    else:
        typer.echo(render_evidence_audit(report))
    if not report.passed:
        raise typer.Exit(4)


def preview_cmd(ctx: typer.Context) -> None:
    opts: Options = ctx.obj
    opts.emit(preview(opts.project, dry_run=opts.dry_run))


@app.command()
def review(
    ctx: typer.Context,
    block: str,
    start_version: int = typer.Option(..., min=1),
    max_rounds: int = typer.Option(3, min=1, max=3),
    actor: str = "controller",
    reason: str = "Review response",
) -> None:
    opts: Options = ctx.obj
    result = review_block(
        opts.project,
        block,
        start_version,
        max_rounds,
        Intent(actor, reason, opts.dry_run),
    )
    opts.emit(result)
    if result.get("passed") is False:
        raise typer.Exit(4)
