"""Thin CLI for plan decisions and bringing existing work into the project."""

from pathlib import Path
from typing import Annotated, Any, Literal

import typer
from pydantic import TypeAdapter

from rebuttalflow.cli.common import Options, Required
from rebuttalflow.controller.domain import Domain
from rebuttalflow.controller.next_actions import proposed_versions
from rebuttalflow.outer_loop.paper import sync_manuscript

projects = typer.Typer()
plans = typer.Typer()
Version = Annotated[int, typer.Option(min=0)]
File = Annotated[Path, typer.Option("--file", exists=True, dir_okay=False)]


def document(path: Path) -> dict[str, Any]:
    return TypeAdapter(dict[str, Any]).validate_json(path.read_bytes())


@projects.command("show")
def show_project(ctx: typer.Context) -> None:
    o: Options = ctx.obj
    o.emit(Domain(o.project).show_project(dry_run=o.dry_run))


@projects.command("update")
def update_project(
    ctx: typer.Context,
    file: File,
    expected_version: Version,
    actor: Required,
    reason: Required,
) -> None:
    o: Options = ctx.obj
    o.emit(
        Domain(o.project).update_project(
            document(file), expected_version, actor, reason, dry_run=o.dry_run
        )
    )


@projects.command("migrate")
def migrate(ctx: typer.Context, dry_run: bool = False) -> None:
    o: Options = ctx.obj
    o.emit(Domain(o.project).migrate(dry_run=dry_run or o.dry_run))


@plans.command("confirm")
def confirm_plan(
    ctx: typer.Context,
    actor: Required,
    reason: Required,
    file: File | None = None,
    all_proposed: bool = False,
) -> None:
    """Confirm a batch of issue, cluster and strategy IDs with their expected versions."""
    o: Options = ctx.obj
    if bool(file) == all_proposed:
        raise typer.BadParameter("Choose exactly one of --file and --all-proposed")
    if file:
        pins = document(file)
    else:
        with o.project.session(dry_run=o.dry_run) as s:
            pins = proposed_versions(s)
    o.emit(Domain(o.project).confirm_plan_batch(pins, actor, reason, dry_run=o.dry_run))


def group(kind: str) -> typer.Typer:
    app = typer.Typer()

    @app.command("list")
    def listing(ctx: typer.Context) -> None:
        o: Options = ctx.obj
        o.emit(Domain(o.project).list(kind, dry_run=o.dry_run))

    @app.command("show")
    def show(ctx: typer.Context, key: str) -> None:
        o: Options = ctx.obj
        o.emit(Domain(o.project).show(kind, key, dry_run=o.dry_run))

    @app.command("propose")
    def propose(
        ctx: typer.Context,
        file: File,
        actor: Required,
        expected_version: Version = 0,
        reason: str = "Submit proposal",
    ) -> None:
        o: Options = ctx.obj
        o.emit(
            Domain(o.project).propose(
                kind, document(file), expected_version, actor, reason, dry_run=o.dry_run
            )
        )

    @app.command("transition")
    def transition(
        ctx: typer.Context,
        key: str,
        to: Required,
        actor: Required,
        expected_version: Version,
        reason: Required,
        build_id: str | None = None,
    ) -> None:
        o: Options = ctx.obj
        o.emit(
            Domain(o.project).transition(
                kind,
                key,
                to,
                expected_version,
                actor,
                reason,
                dry_run=o.dry_run,
                build_id=build_id,
            )
        )

    if kind != "manuscript_change":

        @app.command("confirm")
        def confirm(
            ctx: typer.Context,
            key: str,
            actor: Required,
            expected_version: Version,
            reason: Required,
        ) -> None:
            o: Options = ctx.obj
            o.emit(
                Domain(o.project).transition(
                    kind,
                    key,
                    "confirmed",
                    expected_version,
                    actor,
                    reason,
                    dry_run=o.dry_run,
                )
            )

    return app


clusters = group("cluster")
strategies = group("strategy")
adapt = group("reevaluation")
manuscript = group("manuscript_change")


@manuscript.command("sync")
def sync(
    ctx: typer.Context,
    change_id: str,
    summary: Required,
    issue: Annotated[list[str], typer.Option()],
    actor: Required,
    strategy: Annotated[list[str] | None, typer.Option()] = None,
    base: str | None = None,
    result: str | None = None,
    expected_version: Version = 0,
    reason: str = "Sync manuscript",
) -> None:
    """Register a manual note, or capture tracked Git changes with --base REF."""
    o: Options = ctx.obj
    o.emit(
        sync_manuscript(
            o.project,
            change_id,
            summary,
            issue,
            strategy or [],
            base,
            result,
            expected_version,
            actor,
            reason,
            o.dry_run,
        )
    )


def import_result(
    ctx: typer.Context,
    file: File,
    issue: Annotated[list[str], typer.Option()],
    actor: Required,
    environment_note: str | None = None,
    claim_impacts: File | None = None,
    provenance_kind: Literal[
        "external_import", "manuscript_existing"
    ] = "external_import",
    evidence_id: str | None = None,
    expected_version: Version = 0,
) -> None:
    o: Options = ctx.obj
    o.emit(
        Domain(o.project).record_external_result(
            file,
            issue,
            actor,
            environment_note,
            expected_version=expected_version,
            evidence_id=evidence_id,
            provenance_kind=provenance_kind,
            claim_impacts=document(claim_impacts) if claim_impacts else None,
            dry_run=o.dry_run,
        )
    )


def impact(ctx: typer.Context, entity_type: str, entity_id: str) -> None:
    o: Options = ctx.obj
    o.emit(Domain(o.project).impact(entity_type, entity_id, dry_run=o.dry_run))


def stale(ctx: typer.Context) -> None:
    o: Options = ctx.obj
    o.emit(Domain(o.project).stale(dry_run=o.dry_run))


def disposition(
    ctx: typer.Context,
    key: str,
    value: str,
    actor: Required,
    expected_version: Version,
    reason: str | None = None,
) -> None:
    o: Options = ctx.obj
    Domain(o.project).disposition(
        key, value, reason, expected_version, actor, dry_run=o.dry_run
    )
    o.emit({"id": key, "disposition": value})
