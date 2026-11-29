import json
import subprocess
import sys
from pathlib import Path


def test_installed_cli(tmp_path):
    exe = Path(sys.executable).with_name("rebuttal")

    def cli(*args, code=0):
        run = subprocess.run(
            [exe, "--project-dir", tmp_path, "--json", *args],
            capture_output=True,
            check=False,
            text=True,
            timeout=15,
        )
        assert run.returncode == code, (run.stdout, run.stderr)
        return json.loads(run.stderr if code else run.stdout)

    cli("--dry-run", "init")
    assert not list(tmp_path.iterdir())
    cli("init")
    cli("config", "validate")
    assert cli("status")["issues"] == {}
    args = (
        "issue",
        "create",
        "--id",
        "R1-Q1",
        "--review-id",
        "R1",
        "--source-note-id",
        "note",
        "--original-quote",
        "Why?",
        "--summary",
        "Motivation",
        "--concern",
        "Unclear motivation",
        "--type",
        "clarification",
        "--actor",
        "human:alice",
        "--reason",
        "Review",
    )
    assert cli(*args)["version"] == 1
    assert cli("issue", "list", "--reviewer", "R1")[0]["id"] == "R1-Q1"
    transition = (
        "issue",
        "transition",
        "R1-Q1",
        "--expected-version",
        "1",
        "--actor",
        "human:alice",
        "--reason",
        "Reviewed",
        "--to",
    )
    assert (
        cli(*transition, "submitted", code=3)["error"]["code"] == "invalid_transition"
    )
    assert cli(*transition, "unknown", code=2)["error"]["path"]
    assert cli(*transition, "triaged")["version"] == 2
    assert cli(*transition, "blocked", code=3)["error"]["code"] == "version_conflict"
    assert cli("issue", "show", code=2)["error"]["suggestion"]
    state = tmp_path / ".rebuttal/state"
    before = {p: p.read_bytes() for p in state.glob("*.json")}
    for p in before:
        p.unlink()
    cli("state", "rebuild")
    assert before == {p: p.read_bytes() for p in before}
    assert cli("issue", "show", "R1-Q1")["status"] == "triaged"
