from pathlib import Path
from typing import Annotated

import typer

from rebuttalflow.cli.common import Options
from rebuttalflow.controller.evidence_ctrl import EvidenceController, load_claim
from rebuttalflow.controller.task_ctrl import Intent, problem
from rebuttalflow.inner_loop.evidence import assess

app = typer.Typer(help="Validate archived experiments; inspect or verify evidence.")
claims = typer.Typer(help="Register and human-confirm claim mappings.")
Required = Annotated[str, typer.Option()]
Version = Annotated[int, typer.Option(min=0)]


@app.command("list")
def list_evidence(ctx: typer.Context) -> None:
    o: Options = ctx.obj
    with o.project.session(dry_run=o.dry_run) as s:
        o.emit(list(s.research.evidence.values()))


@app.command("show")
def show(ctx: typer.Context, eid: str) -> None:
    o: Options = ctx.obj
    with o.project.session(dry_run=o.dry_run) as s:
        if eid not in s.research.evidence:
            raise problem("evidence_id", "Unknown evidence; use evidence list", 2)
        o.emit(s.research.evidence[eid])


@app.command("validate")
def validate(
    ctx: typer.Context,
    task_id: str,
    expected_version: int | None = None,
    actor: str = "controller",
    reason: str = "Validate all protocol attempts",
) -> None:
    o: Options = ctx.obj
    e = EvidenceController(o.project).validate(
        task_id, assess, Intent(actor, reason, o.dry_run), expected_version
    )
    o.emit(e)
    if e.validation_status != "validated":
        raise typer.Exit(4)


@app.command("verify")
def verify(
    ctx: typer.Context,
    eid: str,
    expected_version: Version,
    actor: Required,
    reason: Required,
) -> None:
    o: Options = ctx.obj
    o.emit(
        EvidenceController(o.project).verify(
            eid, expected_version, Intent(actor, reason, o.dry_run)
        )
    )


@claims.command("list")
def list_claims(ctx: typer.Context) -> None:
    o: Options = ctx.obj
    with o.project.session(dry_run=o.dry_run) as s:
        o.emit(list(s.research.claims.values()))


@claims.command("register")
def register(
    ctx: typer.Context,
    file: Annotated[Path, typer.Option()],
    expected_version: Version,
    actor: Required,
    reason: Required,
) -> None:
    o: Options = ctx.obj
    o.emit(
        EvidenceController(o.project).mapping(
            load_claim(file), expected_version, Intent(actor, reason, o.dry_run)
        )
    )


@claims.command("confirm")
def confirm(
    ctx: typer.Context,
    claim_id: str,
    expected_version: Version,
    actor: Required,
    reason: Required,
) -> None:
    o: Options = ctx.obj
    o.emit(
        EvidenceController(o.project).confirm(
            claim_id, expected_version, Intent(actor, reason, o.dry_run)
        )
    )
