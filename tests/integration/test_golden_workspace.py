import json
import subprocess
import sys
from pathlib import Path

import pytest

DEMO = Path(__file__).parents[2] / "examples/lightweight_workspace_demo/run.py"


@pytest.mark.parametrize("mode", ["cli", "mcp"])
def test_synthetic_workspace_from_empty_directory(tmp_path, mode):
    project = tmp_path / mode
    p = subprocess.run(
        [sys.executable, str(DEMO), "--via", mode, "--output", str(project)],
        check=False,
        text=True,
        capture_output=True,
        timeout=120,
    )
    assert p.returncode == 0, (p.stdout, p.stderr)
    measured = json.loads((project / "rehearsal.json").read_text())
    assert set(measured["injections"]) == {
        "session_restart",
        "negative_result",
        "manuscript_change",
        "review_change",
        "draft_tamper",
    }
    assert (
        measured["drift_blocked"]
        and measured["clean_audit"]
        and measured["fully_covered"] == 6
    )
    assert measured["sent_to_openreview"] is False
    assert {p.name for p in (project / "rebuttal-export").glob("*.md")} == {
        "R1.md",
        "R2.md",
        "R3.md",
    }
    assert "could not complete" in (project / "rebuttal-export/R2.md").read_text()
