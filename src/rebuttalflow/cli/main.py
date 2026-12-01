import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Any

import typer
from pydantic import ValidationError
from typer._click.exceptions import UsageError
from typer.core import TyperGroup

from rebuttalflow.cli import native_cmd, workspace_cmd
from rebuttalflow.cli.common import Options
from rebuttalflow.cli.demo_cmd import app as demo_app
from rebuttalflow.cli.draft_cmd import app as draft_app
from rebuttalflow.cli.draft_cmd import audit_cmd, preview_cmd
from rebuttalflow.cli.evidence_cmd import app as evidence_app
from rebuttalflow.cli.evidence_cmd import claims
from rebuttalflow.cli.inspector import ui
from rebuttalflow.cli.issue_cmd import app as issue_app
from rebuttalflow.cli.paper_cmd import app as paper_app
from rebuttalflow.cli.publish_cmd import approvals, submit_cmd
from rebuttalflow.cli.review_cmd import app as review_app
from rebuttalflow.cli.task_cmd import agents, digest_cmd
from rebuttalflow.cli.task_cmd import app as task_app
from rebuttalflow.cli.workflow_cmd import app as workflow_app
from rebuttalflow.controller.project import Project, StateError


class DiagnosticGroup(TyperGroup):
    """Keep parser errors (including missing arguments) machine readable too."""

    def main(
        self,
        args: Sequence[str] | None = None,
        prog_name: str | None = None,
        complete_var: str | None = None,
        standalone_mode: bool = True,
        windows_expand_args: bool = True,
        **extra: Any,
    ) -> Any:
        argv = sys.argv[1:] if args is None else args
        try:
            result = super().main(
                argv, prog_name, complete_var, False, windows_expand_args, **extra
            )
        except UsageError as exc:
            error = StateError(
                "invalid_argument",
                "cli",
                exc.format_message(),
                "Check the command's --help and correct its arguments.",
                2,
            )
        except StateError as exc:
            error = exc
        except ValidationError as exc:
            detail = exc.errors(include_input=False, include_url=False)[0]
            error = StateError(
                "invalid_schema",
                ".".join(map(str, detail["loc"])) or "proposal",
                detail["msg"],
                "Correct the input fields and retry.",
                2,
            )
        except OSError as exc:
            error = StateError(
                "io_error",
                str(exc.filename or "workspace"),
                str(exc),
                "Check files and permissions. After a write error, rebuild and inspect state before retrying.",
            )
        else:
            if standalone_mode:
                raise SystemExit(result)
            return result
        typer.echo(
            json.dumps({"error": error.diagnostic()}, ensure_ascii=False)
            if "--json" in argv
            else str(error),
            err=True,
        )
        if standalone_mode:
            raise SystemExit(error.exit_code)
        return error.exit_code


app = typer.Typer(
    name="rebuttal",
    cls=DiagnosticGroup,
    help="RebuttalFlow file-first research harness.",
    add_completion=False,
)
config_app = typer.Typer()
state_app = typer.Typer()
app.add_typer(issue_app, name="issue")
issue_app.command("disposition")(workspace_cmd.disposition)
evidence_app.command("import")(workspace_cmd.import_result)
app.add_typer(workspace_cmd.projects, name="project")
app.add_typer(workspace_cmd.plans, name="plan")
workspace_cmd.plans.command("propose")(native_cmd.plan_proposal)
app.add_typer(native_cmd.mcp, name="mcp")
app.command("setup")(native_cmd.configure)
app.command("next")(native_cmd.next_cmd)
app.command("export")(native_cmd.export)
app.command("ui")(ui)
review_app.command("import-text")(native_cmd.import_text)
app.add_typer(workspace_cmd.clusters, name="cluster")
app.add_typer(workspace_cmd.strategies, name="strategy")
app.add_typer(workspace_cmd.manuscript, name="manuscript")
app.add_typer(workspace_cmd.adapt, name="adapt")
app.command("impact")(workspace_cmd.impact)
app.command("stale")(workspace_cmd.stale)
app.add_typer(evidence_app, name="evidence")
app.add_typer(claims, name="claim")
app.add_typer(paper_app, name="paper")
app.add_typer(workflow_app, name="workflow")
app.add_typer(demo_app, name="demo")
app.add_typer(config_app, name="config")
app.add_typer(state_app, name="state")
app.add_typer(draft_app, name="draft")
app.add_typer(review_app, name="review")
app.add_typer(task_app, name="task")
app.add_typer(agents, name="agent")
app.command("digest")(digest_cmd)
app.command("audit")(audit_cmd)
app.command("preview")(preview_cmd)
app.add_typer(approvals, name="approval")
app.command("submit")(submit_cmd)


@app.callback()
def options(
    ctx: typer.Context,
    project_dir: Annotated[Path, typer.Option(help="Paper project directory.")] = Path(
        "."
    ),
    json_output: Annotated[
        bool, typer.Option("--json", help="Emit machine-readable JSON.")
    ] = False,
    dry_run: Annotated[
        bool, typer.Option(help="Preview without writing state.")
    ] = False,
) -> None:
    ctx.obj = Options(Project(project_dir), json_output, dry_run)


@app.command()
def init(ctx: typer.Context) -> None:
    """Initialize a new .rebuttal workspace."""
    opts: Options = ctx.obj
    opts.emit(opts.project.init(dry_run=opts.dry_run))


@config_app.command()
def validate(ctx: typer.Context) -> None:
    """Validate the project configuration and local paths."""
    opts: Options = ctx.obj
    config = opts.project.validate_config()
    opts.emit({"valid": True, "project_name": config.project_name})


@app.command()
def status(ctx: typer.Context) -> None:
    """Summarize entity counts by state."""
    opts: Options = ctx.obj
    opts.emit(opts.project.status(dry_run=opts.dry_run))


@state_app.command()
def rebuild(ctx: typer.Context) -> None:
    """Replay the audit log and rebuild registered snapshots and draft artifacts."""
    opts: Options = ctx.obj
    opts.emit(opts.project.rebuild(dry_run=opts.dry_run))
