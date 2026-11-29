"""Trusted entrypoint copied into the fixture's initial Git commit, not agent-editable."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryFile
from typing import Any


def measure(source: str, seed: int) -> list[dict[str, Any]]:
    exe = str(Path(sys.executable).resolve())
    policy = (
        '(version 1)(deny default)(import "system.sb")(deny network*)(deny process-fork)(deny file-write*)'
        "(allow sysctl-read)(allow file-read-metadata)"
        f"(allow process-exec (literal {json.dumps(exe)}))"
        f"(allow file-read* file-map-executable (subpath {json.dumps(sys.base_prefix)}))"
    )
    code = (
        "import resource\nresource.setrlimit(resource.RLIMIT_CPU,(20,20))\n"
        "resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))\n"
        f"exec(compile({source!r},'algorithm.py','exec'))\n"
        f"import json\nprint(json.dumps(measure({seed}),allow_nan=False))"
    )
    with TemporaryFile() as out, TemporaryFile() as err:
        p = subprocess.run(
            ["/usr/bin/sandbox-exec", "-p", policy, exe, "-I", "-S", "-B", "-"],
            input=code.encode(),
            stdout=out,
            stderr=err,
            timeout=25,
            env={},
            cwd="/",
            check=False,
        )
        if p.returncode:
            err.seek(0)
            raise RuntimeError(
                f"Isolated experiment exited {p.returncode}: "
                + err.read(2000).decode(errors="replace")
            )
        out.seek(0)
        rows = json.load(out)
    if not isinstance(rows, list) or any(
        not isinstance(r, dict) or set(r) != {"baseline", "variable", "metrics"}
        for r in rows
    ):
        raise ValueError("Expected measured rows with baseline, variable and metrics")
    return rows


def collect(protocol: dict[str, Any]) -> None:
    source = Path("algorithm.py").read_text(encoding="utf-8")
    rows = [
        {
            **row,
            "seed": seed,
            "fixed_variables": protocol["fixed_variables"],
            "precision": "fp64",
            "protocol_deviation": None,
        }
        for seed in protocol["seeds"]
        for row in measure(source, seed)
    ]
    Path(os.environ["REBUTTAL_METRICS_PATH"]).write_text(
        json.dumps({"observations": rows}, allow_nan=False)
    )
