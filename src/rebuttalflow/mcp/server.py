"""Newline-delimited JSON-RPC. stdout is exclusively the MCP transport."""

import json
import sys
from typing import Any, TextIO

from pydantic import TypeAdapter, ValidationError
from pydantic_core import to_jsonable_python

from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.orchestrator.native import WorkspaceTools

TOOLS = (
    "rebuttal_brief",
    "get_context",
    "upsert_issues",
    "get_battle_map",
    "recon_references",
    "bind_metric",
    "sync_metrics",
    "save_draft",
    "check_preflight",
    "manage_feedback",
)
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")


def handle(
    project: Project, request: Any, *, dry_run: bool = False
) -> dict[str, Any] | None:
    ident = request.get("id") if isinstance(request, dict) else None
    envelope = {"jsonrpc": "2.0", "id": ident}

    def error(code: int, message: str) -> dict[str, Any]:
        return {**envelope, "error": {"code": code, "message": message}}

    if (
        not isinstance(request, dict)
        or request.get("jsonrpc") != "2.0"
        or not isinstance(request.get("method"), str)
        or type(ident) not in (int, str, type(None))
    ):
        return error(-32600, "Invalid Request")
    if "id" not in request:
        return None
    params = request.get("params", {})
    if not isinstance(params, dict):
        return error(-32602, "Expected named parameters")
    native = WorkspaceTools(project, dry_run)
    method = request["method"]
    result: dict[str, Any]
    if method == "initialize":
        version = params.get("protocolVersion")
        result = {
            "protocolVersion": version if version in VERSIONS else VERSIONS[0],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "rebuttalflow", "version": "0.3.0"},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {
            "tools": [
                {
                    "name": n,
                    "description": getattr(native, n).__doc__,
                    "inputSchema": TypeAdapter(getattr(native, n)).json_schema(),
                }
                for n in TOOLS
            ]
        }
    elif method == "tools/call":
        name = params.get("name")
        if name not in TOOLS:
            return error(
                -32602, "Unknown tool; human decisions are not available over MCP"
            )
        args = params.get("arguments", {})
        if not isinstance(args, dict):
            return error(-32602, "Expected tool arguments object")
        try:
            value = TypeAdapter(getattr(native, name)).validate_python(args)
            content = (
                value
                if isinstance(value, str)
                else json.dumps(
                    to_jsonable_python(value), ensure_ascii=False, allow_nan=False
                )
            )
            result = {"content": [{"type": "text", "text": content}], "isError": False}
        except (StateError, ValidationError, OSError, ValueError) as exc:
            message = (
                exc.diagnostic()
                if isinstance(exc, StateError)
                else {"message": str(exc)}
            )
            result = {
                "content": [{"type": "text", "text": json.dumps(message)}],
                "isError": True,
            }
    else:
        return error(-32601, "Method not found")
    return {**envelope, "result": result}


def serve(
    project: Project,
    *,
    dry_run: bool = False,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
) -> None:
    stream, output = stdin or sys.stdin, stdout or sys.stdout
    for line in stream:
        try:
            reply = handle(project, json.loads(line), dry_run=dry_run)
        except json.JSONDecodeError:
            reply = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            }
        if reply is not None:
            print(json.dumps(reply, ensure_ascii=False), file=output, flush=True)
