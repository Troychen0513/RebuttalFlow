"""Smoke-test a wheel installation outside the checkout.

Run with the installation's interpreter: /path/to/venv/bin/python -I /path/to/this.py
Only synthetic local data is used; no agent or external network is contacted.
"""

import http.client
import importlib
import json
import os
import re
import subprocess
import sys
import sysconfig
import tempfile
import time
from pathlib import Path

TIMEOUT = 30
REPLY = "Package smoke response with $x$ notation."


def verify_ui(command: list[str], root: Path, env: dict[str, str]) -> None:
    log = root / "inspector.log"
    with log.open("w", encoding="utf-8") as output:
        server = subprocess.Popen(
            [*command, "ui", "--port", "0"],
            cwd=root,
            env=env,
            stdout=output,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + TIMEOUT
            while time.monotonic() < deadline:
                text = log.read_text(encoding="utf-8")
                if server.poll() is not None:
                    raise RuntimeError(f"Inspector exited before startup:\n{text}")
                match = re.search(r"http://127\.0\.0\.1:(\d+)", text)
                if match:
                    port = int(match[1])
                    break
                time.sleep(0.1)
            else:
                raise TimeoutError(f"Inspector startup timed out:\n{text}")
            for path, kind in {
                "/": "text/html",
                "/inspector.css": "text/css",
                "/inspector.js": "text/javascript",
                "/mark.svg": "image/svg+xml",
                "/icons.svg": "image/svg+xml",
                "/katex.min.js": "text/javascript",
                "/math.js": "text/javascript",
            }.items():
                connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    connection.request("GET", path)
                    response = connection.getresponse()
                    assert response.status == 200, (path, response.status)
                    assert kind in response.getheader("Content-Type", ""), path
                    assert response.read(), f"Empty packaged resource: {path}"
                finally:
                    connection.close()
        except Exception as exc:
            raise RuntimeError(
                f"Inspector smoke check failed:\n{log.read_text(encoding='utf-8')}"
            ) from exc
        finally:
            if server.poll() is None:
                server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
    print("PASS: installed Inspector serves all seven loopback assets", flush=True)


def main() -> None:
    assert sys.prefix != sys.base_prefix, "Run this check with the wheel's venv"
    package = importlib.import_module("rebuttalflow")
    location = Path(package.__file__).resolve()
    site_packages = Path(sysconfig.get_path("purelib")).resolve()
    assert location.is_relative_to(site_packages), (
        f"Imported {location}, expected the wheel inside {site_packages}"
    )
    print(f"PASS: importing installed package from {location}", flush=True)
    scripts = Path(sysconfig.get_path("scripts"))
    env = {k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", "PYTHONHOME"}}
    with tempfile.TemporaryDirectory(prefix="rebuttal-wheel-") as directory:
        root = Path(directory).resolve()
        command = [str(scripts / "rebuttal"), "--project-dir", str(root)]

        def run(args: list[str], stdin: str | None = None) -> str:
            result = subprocess.run(
                args,
                cwd=root,
                env=env,
                input=stdin,
                text=True,
                capture_output=True,
                timeout=TIMEOUT,
            )
            if result.returncode:
                raise RuntimeError(
                    f"Command failed ({result.returncode}): {args}\n"
                    f"{result.stdout}\n{result.stderr}"
                )
            return result.stdout

        for name in ("rebuttal", "rebuttalflow"):
            assert "Usage:" in run([str(scripts / name), "--help"]), name
        (root / "reviews.md").write_text(
            "# R1\nPlease clarify the notation.\n", encoding="utf-8"
        )
        run([*command, "init", "reviews.md"])
        setup = json.loads(run([*command, "setup", "codex", "--write"]))
        assert "rebuttal_brief" in Path(setup["skill"]).read_text(encoding="utf-8")
        assert Path(setup["config"]).is_file()
        print("PASS: both CLI entry points and packaged setup skill", flush=True)

        requests = [
            {
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-11-25"},
            },
            {"method": "notifications/initialized"},
            {"id": 2, "method": "tools/list"},
            {
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "save_draft",
                    "arguments": {"target": "R1", "template_text": REPLY},
                },
            },
        ]
        messages = "".join(json.dumps({"jsonrpc": "2.0", **r}) + "\n" for r in requests)
        replies = [
            json.loads(line)
            for line in run([*command, "mcp", "serve"], messages).splitlines()
        ]
        assert [reply["id"] for reply in replies] == [1, 2, 3]
        assert replies[0]["result"]["serverInfo"]["name"] == "rebuttalflow"
        assert {"save_draft", "rebuttal_brief"} <= {
            tool["name"] for tool in replies[1]["result"]["tools"]
        }
        assert replies[2]["result"]["isError"] is False, replies[2]
        print(
            "PASS: installed MCP initializes, lists tools and saves a draft", flush=True
        )

        run([*command, "share"])
        assert "Package smoke response" in (root / "review-pack.html").read_text(
            encoding="utf-8"
        )
        run([*command, "export"])
        assert (root / "rebuttal-export/R1.md").read_text(encoding="utf-8") == REPLY
        print(
            "PASS: offline share and Markdown export from the installed wheel",
            flush=True,
        )
        verify_ui(command, root, env)
    print("Installed-wheel smoke check passed.", flush=True)


if __name__ == "__main__":
    main()
