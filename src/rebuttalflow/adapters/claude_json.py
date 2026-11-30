"""Isolated Claude Code CLI sessions that return structured proposals only."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from rebuttalflow.adapters.process import launch
from rebuttalflow.adapters.proposal_session import (
    SANDBOX,
    proposal_prompt,
    require_sandbox,
)

AUTH_HINT = (
    "Use a normal macOS terminal with a current native Claude Code CLI and export "
    "exactly one of CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY."
)


def binary() -> Path:
    search = os.pathsep.join(p for p in os.get_exec_path() if os.path.isabs(p))
    found = shutil.which("claude", path=search)
    if not found:
        raise ValueError("Install the native Claude Code CLI on PATH")
    return Path(found).resolve()


def credential() -> str:
    names = [
        name
        for name in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")
        if os.environ.get(name, "").strip()
    ]
    if len(names) != 1:
        raise ValueError(AUTH_HINT)
    return names[0]


def sandbox(exe: Path, cwd: Path) -> list[str]:
    # Runtime files and scratch are readable; host files, including other /tmp
    # workspaces and the dispatch archive, are not. The worker inherits log FDs.
    readable = " ".join(
        f"(require-not (subpath {json.dumps(str(p))}))"
        for p in (cwd, "/System", "/usr/lib", "/usr/share", "/private/etc/ssl")
    )
    executable = f"(literal {json.dumps(str(exe))})"
    policy = (
        f"(version 1)(allow default)"
        f"(deny file-read-data (require-all {readable} (require-not {executable})"
        f' (require-not (literal "/" "/dev/null" "/dev/random" "/dev/urandom"))))'
        f"(deny file-write* (require-all (require-not (subpath {json.dumps(str(cwd))}))"
        f' (require-not (literal "/dev/null"))))'
        f"(deny process-exec (require-not {executable}))"
    )
    return [SANDBOX, "-p", policy, str(exe)]


def preflight() -> None:
    require_sandbox()
    credential()
    with TemporaryDirectory(prefix="rebuttal-claude-") as tmp:
        cwd = Path(tmp).resolve()
        probe = subprocess.run(
            [*sandbox(binary(), cwd), "--version"],
            cwd=cwd,
            env={"HOME": str(cwd), "TMPDIR": str(cwd), "PATH": os.defpath},
            capture_output=True,
            timeout=15,
            check=False,
        )
    if probe.returncode or b"Claude Code" not in probe.stdout:
        raise ValueError("Claude Code could not start inside the proposal sandbox")


def request(
    role: str,
    instruction: str,
    context: object,
    schema: dict[str, Any],
    archive: Path,
    timeout: float,
    *,
    fictional: bool = True,
) -> str:
    auth = credential()
    exe = binary()
    prompt_path = archive / "prompt.txt"
    prompt_path.write_text(
        proposal_prompt(role, instruction, context, schema, fictional), encoding="utf-8"
    )
    with TemporaryDirectory(prefix="rebuttal-claude-") as tmp:
        cwd = Path(tmp).resolve()
        code, status = launch(
            [
                *sandbox(exe, cwd),
                "--print",
                "--safe-mode",
                "--setting-sources",
                "",
                "--settings",
                '{"disableAllHooks":true}',
                "--strict-mcp-config",
                "--mcp-config",
                '{"mcpServers":{}}',
                "--no-chrome",
                "--no-session-persistence",
                "--tools",
                "",
                "--permission-mode",
                "dontAsk",
                "--max-turns",
                "2",
                "--output-format",
                "json",
                "--json-schema",
                json.dumps(schema),
            ],
            cwd,
            archive,
            timeout,
            prefixes=[],
            credentials=(auth,),
            extra={
                "HOME": str(cwd),
                "TMPDIR": str(cwd),
                "CLAUDE_CONFIG_DIR": str(cwd / ".claude"),
                "DISABLE_NONESSENTIAL_TRAFFIC": "1",
            },
            stdin_path=prompt_path,
        )
    stdout = archive / "stdout.log"
    if status != "succeeded" or code or stdout.stat().st_size > 512_000:
        raise ValueError(
            f"Claude Code {role} {status} (exit {code}); inspect {stdout} and stderr.log"
        )
    result = json.loads(stdout.read_bytes())
    if (
        not isinstance(result, dict)
        or result.get("type") != "result"
        or result.get("subtype") != "success"
        or result.get("is_error") is not False
        or result.get("permission_denials")
        or not isinstance(result.get("structured_output"), dict)
    ):
        raise ValueError("Claude Code did not return a successful structured proposal")
    raw = json.dumps(result["structured_output"], allow_nan=False)
    (archive / "answer.json").write_text(raw, encoding="utf-8")
    return raw
