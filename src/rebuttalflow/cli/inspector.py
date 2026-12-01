"""Trusted local browser companion. No arbitrary file, command, approval or publish API."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from typing import Any, cast

import typer
from pydantic import BaseModel, ValidationError
from pydantic_core import to_jsonable_python

from rebuttalflow.cli.common import Options
from rebuttalflow.controller.domain import Domain
from rebuttalflow.controller.inspection import inspect_project
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.outer_loop.drafting.export import export_replies
from rebuttalflow.outer_loop.linters import audit

ASSETS = {
    "": ("index.html", "text/html; charset=utf-8"),
    "inspector.css": ("inspector.css", "text/css"),
    "inspector.js": ("inspector.js", "text/javascript"),
    "mark.svg": ("mark.svg", "image/svg+xml"),
    "icons.svg": ("icons.svg", "image/svg+xml"),
}
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'"


class Decision(BaseModel, extra="forbid"):
    actor: str
    reason: str


class PlanDecision(Decision):
    plan: dict[str, dict[str, int]]


class PivotDecision(Decision):
    reevaluation_id: str
    expected_version: int


class Inspector(ThreadingHTTPServer):
    def __init__(self, project: Project, port: int):
        self.project = project
        project.validate_config()
        super().__init__(("127.0.0.1", port), Handler)
        self.authority = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.authority


class Handler(BaseHTTPRequestHandler):
    @property
    def host(self) -> Inspector:
        return cast(Inspector, self.server)

    def log_message(self, format: str, *args: Any) -> None:
        pass  # Do not log private paper data.

    def reply(self, code: int, data: Any, kind: str = "application/json") -> None:
        body = (
            data
            if isinstance(data, bytes)
            else json.dumps(to_jsonable_python(data), ensure_ascii=False).encode()
        )
        self.send_response(code)
        for k, v in {
            "Content-Type": kind,
            "Content-Length": str(len(body)),
            "Cache-Control": "no-store",
            "Content-Security-Policy": CSP,
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
            "X-Content-Type-Options": "nosniff",
        }.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def allowed(self, write: bool) -> bool:
        origins = self.headers.get_all("Origin")
        if (
            self.headers.get_all("Host") != [self.host.authority]
            or (origins != [self.host.origin] and (write or origins is not None))
            or self.headers.get("Sec-Fetch-Site") == "cross-site"
            and (write or self.path != "/")
        ):
            self.reply(403, {"error": "Expected same-origin loopback request"})
            return False
        return True

    def do_GET(self) -> None:
        if not self.allowed(False):
            return
        if self.path == "/api/workspace":
            try:
                self.reply(200, inspect_project(self.host.project))
            except (StateError, OSError, ValueError):
                self.reply(409, {"error": "Check the workspace using rebuttal status"})
        elif self.path.startswith("/") and self.path[1:] in ASSETS:
            name, kind = ASSETS[self.path[1:]]
            self.reply(
                200,
                files("rebuttalflow.cli")
                .joinpath("inspector_assets", name)
                .read_bytes(),
                kind,
            )
        else:
            self.reply(404, {"error": "Unknown resource"})

    def do_POST(self) -> None:
        if not self.allowed(True):
            return
        if self.path not in {
            "/api/confirm-plan",
            "/api/confirm-adaptation",
            "/api/audit",
            "/api/impact",
            "/api/preview",
            "/api/export",
        }:
            self.reply(404, {"error": "Unknown operation"})
            return
        if self.headers.get_content_type() != "application/json" or self.headers.get(
            "Transfer-Encoding"
        ):
            self.reply(415, {"error": "Expected JSON"})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 65536:
                raise ValueError("Invalid body size")
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise TypeError("Expected object")
            p = self.host.project
            domain = Domain(p)
            result: object
            if self.path == "/api/confirm-plan":
                plan = PlanDecision.model_validate(body)
                result = domain.confirm_plan_batch(plan.plan, plan.actor, plan.reason)
            elif self.path == "/api/confirm-adaptation":
                pivot = PivotDecision.model_validate(body)
                result = domain.confirm_adaptation(
                    pivot.reevaluation_id,
                    pivot.expected_version,
                    pivot.actor,
                    pivot.reason,
                )
            elif self.path == "/api/impact" and set(body) == {
                "entity_type",
                "entity_id",
            }:
                result = domain.impact(body["entity_type"], body["entity_id"])
            elif body:
                raise ValueError("Unexpected fields")
            elif self.path == "/api/audit":
                report = audit(p, reuse=True)
                result = {"passed": report.passed, "findings": report.findings}
            elif self.path in {"/api/export", "/api/preview"}:
                result = export_replies(
                    p, dry_run=self.path == "/api/preview", inspector=True
                )
            else:
                raise ValueError("Invalid impact request")
            self.reply(200, result)
        except StateError as exc:
            self.reply(
                {2: 400, 3: 409, 4: 422, 5: 403}.get(exc.exit_code, 409),
                {"error": exc.reason, "code": exc.code},
            )
        except (OSError, ValueError, ValidationError, TypeError):
            self.reply(400, {"error": "Invalid request fields or workspace artifact"})


def run(project: Project, port: int) -> None:
    with Inspector(project, port) as server:
        print("RebuttalFlow: " + server.origin, flush=True)
        server.serve_forever()


def ui(ctx: typer.Context, project_dir: Path | None = None, port: int = 8766) -> None:
    """Inspect one persistent local workspace; never post to a venue."""
    o: Options = ctx.obj
    p = Project(project_dir) if project_dir else o.project
    if o.dry_run:
        o.emit(
            {
                "host": "127.0.0.1",
                "port": port,
                "project_dir": str(p.workspace.project_dir),
            }
        )
    else:
        if not 0 <= port <= 65535:
            raise typer.BadParameter("Invalid port")
        run(p, port)
