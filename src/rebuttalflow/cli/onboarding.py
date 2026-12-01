"""Project-local client configuration; never edit global client settings."""

import json
import sys
import tomllib
from importlib.resources import files
from pathlib import Path
from typing import Any, Literal


def invalid(field: str, message: str) -> ValueError:
    return ValueError(f"{field}: {message}")


Client = Literal["codex", "claude", "cursor"]


def setup(root: Path, client: Client, write: bool) -> dict[str, Any]:
    root = root.resolve()
    config = (
        root
        / {
            "codex": ".codex/config.toml",
            "claude": ".mcp.json",
            "cursor": ".cursor/mcp.json",
        }[client]
    )
    skill = (
        root
        / {"codex": ".agents", "cursor": ".cursor", "claude": ".claude"}[client]
        / "skills/rebuttalflow/SKILL.md"
    )
    binary = Path(sys.executable).parent / "rebuttal"
    server = {
        "command": str(binary),
        "args": ["--project-dir", str(root), "mcp", "serve"],
    }
    snippet = (
        "[mcp_servers.rebuttalflow]\ncommand = "
        + json.dumps(str(binary))
        + "\nargs = "
        + json.dumps(server["args"])
        + "\n"
        if client == "codex"
        else json.dumps({"mcpServers": {"rebuttalflow": server}}, indent=2) + "\n"
    )
    if write:
        content = files("rebuttalflow.cli").joinpath("resources/SKILL.md").read_text()
        for path in (config, skill):
            if path.resolve() != path:
                raise invalid("setup", "Refusing symlinked client configuration")
        # Do not overwrite existing client configuration. Matching installations are idempotent.
        if config.exists():
            try:
                current = (
                    tomllib.loads(config.read_text())
                    if client == "codex"
                    else json.loads(config.read_text())
                )
                registered = current.get(
                    "mcp_servers" if client == "codex" else "mcpServers", {}
                ).get("rebuttalflow")
            except (ValueError, AttributeError) as exc:
                raise invalid(
                    "setup", "Invalid existing client config; use the printed snippet"
                ) from exc
            if registered != server:
                raise invalid(
                    "setup",
                    "Existing config preserved; merge the printed snippet manually",
                )
        if skill.exists() and skill.read_text() != content:
            raise invalid("setup", "Existing skill differs; not overwriting")
        for path, body in ((skill, content), (config, snippet)):
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("x", encoding="utf-8") as f:
                    f.write(body)
    return {
        "client": client,
        "config": str(config),
        "skill": str(skill),
        "snippet": snippet,
        "written": write,
    }
