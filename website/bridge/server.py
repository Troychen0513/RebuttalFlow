"""Run with the repository venv: python website/bridge/server.py."""

import argparse
import json
import mimetypes
import os
import re
import secrets
import shutil
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.util import find_spec
from pathlib import Path

from workflow import Denied, Session, StateError

HOST, PORT = "127.0.0.1", 8765
AUTHORITY = f"{HOST}:{PORT}"
ORIGIN = f"http://{AUTHORITY}"
DIST = Path(__file__).resolve().parents[1] / "dist"
AGENTS = {"codex": "codex", "claude": "claude_code"}


class Bridge(ThreadingHTTPServer):
    def __init__(self, parent=None, *, agent="codex"):
        self.sessions = {}
        self.agent = agent
        self.adapter = AGENTS[agent]
        self.parent = Path(parent or tempfile.gettempdir()).resolve()
        if any((p / ".git").exists() for p in (self.parent, *self.parent.parents)):
            raise ValueError("Private workspace parent must be outside Git")
        super().__init__((HOST, PORT), Handler)

    def handle_error(self, *_):
        # Socket disconnects and provider exceptions must not echo request contents.
        pass


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, status, body, kind="application/json"):
        data = (
            body
            if isinstance(body, bytes)
            else json.dumps(body, ensure_ascii=False).encode()
        )
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def allowed(self, write=False):
        # Same-origin UI only. No wildcard CORS, DNS aliases, or browser LAN access.
        origin = self.headers.get("Origin")
        public_entry = (
            not write
            and self.path == "/"
            and self.headers.get("Sec-Fetch-Mode") == "navigate"
        )
        ok = (
            self.headers.get_all("Host") == [AUTHORITY]
            and (public_entry or self.headers.get("Sec-Fetch-Site") != "cross-site")
            and (
                self.headers.get_all("Origin") == [ORIGIN]
                or (not write and origin is None)
            )
        )
        if not ok:
            self.reply(403, {"error": "Loopback Studio origin required."})
        return ok

    def session(self):
        m = re.fullmatch(
            r"/api/sessions/([A-Za-z0-9_-]{32})/(sync|step|events)", self.path
        )
        if m:
            return self.server.sessions.get(m[1]), m[2]
        return None, None

    def do_GET(self):
        if not self.allowed():
            return
        if self.path == "/api/health":
            return self.reply(
                200,
                {
                    "ok": True,
                    "mode": "local_bridge",
                    "openreview_installed": find_spec("openreview") is not None,
                    "codex_available": bool(shutil.which("codex")),
                    "adapter": self.server.adapter,
                    "agent_available": bool(shutil.which(self.server.agent)),
                },
            )
        sess, action = self.session()
        if sess and action == "events":
            return self.stream(sess)
        name = "index.html" if self.path == "/" else self.path.removeprefix("/")
        if (
            not re.fullmatch(
                r"(index\.html|mark\.svg|third-party-licenses\.txt|assets/[\w.-]+)",
                name,
            )
            or not (DIST / name).is_file()
        ):
            return self.reply(
                404, {"error": "Not found; build the Studio with npm run build."}
            )
        self.reply(
            200,
            (DIST / name).read_bytes(),
            mimetypes.guess_type(name)[0] or "application/octet-stream",
        )

    def do_POST(self):
        if not self.allowed(True):
            return
        if self.headers.get("Content-Type", "").split(";")[
            0
        ] != "application/json" or self.headers.get("Transfer-Encoding"):
            return self.reply(415, {"error": "Use JSON."})
        body = {}
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 32768:
                return self.reply(413, {"error": "Request too large or empty."})
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise Denied("Use a JSON object.")
            if self.path == "/api/sessions":
                if set(body) != {"forum_url"}:
                    raise Denied("Provide only the OpenReview forum URL.")
                if len(self.server.sessions) >= 64:
                    raise Denied("Session limit reached; restart the bridge.")
                from rebuttalflow.outer_loop.ingestion.author import forum_id

                fid = forum_id(body["forum_url"])
                key = secrets.token_urlsafe(24)
                root = Path(
                    tempfile.mkdtemp(prefix="rebuttal-studio-", dir=self.server.parent)
                )
                sess = Session(root, fid, adapter=self.server.adapter)
                self.server.sessions[key] = sess
                return self.reply(201, {"session_id": key, **sess.view})
            sess, action = self.session()
            if not sess or action not in ("step", "sync"):
                return self.reply(404, {"error": "Unknown endpoint."})
            keys = (
                {"forum_url", "email", "password", "review_invitation"}
                if action == "sync"
                else {"action", "revision", "confirm", "issues"}
            )
            if set(body) - keys:
                raise Denied("Unsupported request fields.")
            if not sess.lock.acquire(blocking=False):
                return self.reply(409, {"error": "Another action is in progress."})
            try:
                if action == "sync" and find_spec("openreview") is None:
                    raise Denied(
                        "Install the reader: python -m pip install -e '.[openreview]'"
                    )
                result = sess.sync(body) if action == "sync" else sess.step(body)
            except StateError as exc:
                # Only return the code. Free-form errors can contain private drafts or SDK response bodies.
                sess.update("blocked", sess.view["node"], {"error": exc.code})
                hint = {
                    "author_login_declined": "OpenReview login declined. Check the account in your personal terminal.",
                    "interactive_login_required": "Interactive login or MFA is required. Use the personal terminal CLI.",
                    "claude_code_unavailable": "Start the bridge in a normal macOS terminal with native Claude Code and exactly one of CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY.",
                }.get(exc.code, exc.code)
                return self.reply(409, {"error": hint, "workspace": str(sess.root)})
            finally:
                sess.lock.release()
            return self.reply(200, result)
        except Denied as exc:
            return self.reply(409, {"error": str(exc)})
        except (KeyError, ValueError, TypeError, StateError):
            return self.reply(400, {"error": "Invalid input or unsupported snapshot."})
        except Exception:  # noqa: BLE001 - provider exception text may contain credentials
            return self.reply(
                409,
                {
                    "error": "Local operation stopped. Inspect the private workspace or use the personal terminal CLI."
                },
            )
        finally:
            if isinstance(body, dict):
                body.clear()

    def stream(self, sess):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            last = int(self.headers.get("Last-Event-ID", "0"))
            with sess.project.workspace.log.open("rb") as log:
                index = 0
                while True:
                    pos = log.tell()
                    line = log.readline()
                    if not line.endswith(b"\n"):
                        log.seek(pos)
                        self.wfile.write(b": heartbeat\n\n")
                        self.wfile.flush()
                        time.sleep(0.5)
                        continue
                    index += 1
                    if index <= last:
                        continue
                    event = json.loads(line)
                    # Project the real log; never stream private event payloads wholesale.
                    safe = {
                        k: event.get(k)
                        for k in (
                            "event_id",
                            "timestamp",
                            "actor",
                            "entity_type",
                            "entity_id",
                            "action",
                            "old_state",
                            "new_state",
                        )
                    }
                    self.wfile.write(
                        f"id: {index}\ndata: {json.dumps(safe)}\n\n".encode()
                    )
                    self.wfile.flush()
        except (ValueError, OSError):
            return


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--project-dir",
        type=Path,
        help="Inspect this persistent workspace instead of creating temporary sessions.",
    )
    parser.add_argument(
        "--port", type=int, default=8766, help="Port for the persistent inspector."
    )
    parser.add_argument(
        "--workspace-parent",
        help="Existing private parent outside Git; every session gets a fresh directory.",
    )
    parser.add_argument(
        "--agent",
        choices=AGENTS,
        default="codex",
        help="Agent used for each new session.",
    )
    opts = parser.parse_args()
    os.umask(0o077)
    if opts.project_dir:
        from rebuttalflow.cli.inspector import run
        from rebuttalflow.controller.project import Project

        run(Project(opts.project_dir), opts.port)
        raise SystemExit(0)
    with Bridge(opts.workspace_parent, agent=opts.agent) as http:
        print("Local Workflow Studio: " + ORIGIN, flush=True)
        http.serve_forever()
