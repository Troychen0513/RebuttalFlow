"""Trusted local browser companion. No arbitrary file, command, approval or publish API."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from typing import Any, cast

from pydantic_core import to_jsonable_python

from rebuttalflow.controller.project import Project, StateError

ASSETS = {
    "": ("index.html", "text/html; charset=utf-8"),
    "inspector.css": ("inspector.css", "text/css"),
    "inspector.js": ("inspector.js", "text/javascript"),
    "mark.svg": ("mark.svg", "image/svg+xml"),
    "icons.svg": ("icons.svg", "image/svg+xml"),
}
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'"


class Inspector(ThreadingHTTPServer):
    def __init__(self, project: Project, port: int):
        self.project = project
        project.config()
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
                self.reply(200, self.host.project.read())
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


def run(project: Project, port: int) -> None:
    with Inspector(project, port) as server:
        print("RebuttalFlow: " + server.origin, flush=True)
        server.serve_forever()
