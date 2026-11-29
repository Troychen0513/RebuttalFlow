import json
import shlex
import sys

import pytest
from pydantic import ValidationError

from rebuttalflow.adapters import codex_json
from rebuttalflow.inner_loop.runner.demo_collector import measure
from rebuttalflow.models.rehearsal import Design


def test_reject_duplicate_design_axes_and_over_budget_grid():
    plan = {
        "key": "binding",
        "hypothesis": "Grounded scores may differ.",
        "design": "Paired toy draws.",
        "arms": ["bag", "pairs"],
        "conditions": ["clean"],
        "metrics": ["accuracy"],
        "seeds": [11, 23, 47],
    }
    for overrides in (
        {"arms": ["bag", "bag"]},
        {"metrics": ["a"] * 5},
        {"seeds": [1, 2, 2]},
        {"key": "../../escape"},
        {"answers": [1]},
    ):
        with pytest.raises(ValidationError):
            Design.model_validate({**plan, **overrides})


def test_demo_fails_closed_without_an_experiment_sandbox(monkeypatch):
    monkeypatch.setattr(codex_json.sys, "platform", "not-supported")
    with pytest.raises(ValueError, match="refusing unsandboxed"):
        codex_json.preflight()


@pytest.mark.skipif(sys.platform != "darwin", reason="Seatbelt integration")
def test_unsupported_nested_sandbox_is_rejected_before_login(monkeypatch):
    calls = []

    def forbidden(cmd, **kwargs):
        calls.append(cmd[0])
        return codex_json.subprocess.CompletedProcess(cmd, 71)

    monkeypatch.setattr(codex_json.subprocess, "run", forbidden)
    with pytest.raises(ValueError, match="normal macOS terminal"):
        codex_json.preflight()
    assert calls == ["/usr/bin/sandbox-exec"]


@pytest.mark.skipif(sys.platform != "darwin", reason="Seatbelt integration")
def test_untrusted_measurements_cannot_access_host_files(tmp_path):
    secret = tmp_path / "private.txt"
    secret.write_text("canary")
    for operation in (
        f"open({str(secret)!r}).read()",
        f"open({str(secret)!r},'w')",
        "__import__('os').fork()",
        "__import__('socket').socket().bind(('127.0.0.1',0))",
    ):
        with pytest.raises(RuntimeError, match="Isolated experiment exited"):
            measure(f"def measure(seed):\n    {operation}\n    return []", 1)
    assert secret.read_text() == "canary"


@pytest.mark.skipif(sys.platform != "darwin", reason="Seatbelt integration")
def test_codex_session_scrubs_secrets_and_rejects_tool_use(tmp_path, monkeypatch):
    root = tmp_path / "project"
    dispatches = root / ".rebuttal" / "dispatches"
    dispatches.mkdir(parents=True)
    private = root / "previous-answer"
    private.write_text("must stay unreadable")
    shim = tmp_path / "codex"
    monkeypatch.setattr(codex_json, "binary", lambda: shim)
    monkeypatch.setenv("OPENREVIEW_PUBLISHER_TOKEN", "must-not-inherit")
    monkeypatch.setenv("OPENAI_API_KEY", "must-not-inherit")
    for i, item in enumerate(("agent_message", "command_execution")):
        archive = dispatches / str(i)
        archive.mkdir()
        shim.write_text(
            "#!/bin/sh\nset -eu\n"
            + 'test -z "${OPENREVIEW_PUBLISHER_TOKEN:-}${OPENAI_API_KEY:-}"\n'
            + "if /bin/cat "
            + shlex.quote(str(private))
            + " >/dev/null 2>&1; then exit 8; fi\n"
            + f"if /usr/bin/touch {shlex.quote(str(root / 'unauthorized'))} 2>/dev/null; then exit 9; fi\n"
            + 'while test "$1" != "-o"; do shift; done\nprintf "{}" > "$2"\n'
            + f"""echo '{{"type":"item.completed","item":{{"type":"{item}"}}}}'\n"""
            + """echo '{"type":"turn.completed"}'\n"""
        )
        shim.chmod(0o700)
        if i:
            with pytest.raises(ValueError, match="Unexpected tool use"):
                codex_json.request("critic", "Review it", {}, {}, archive, 10)
        else:
            assert (
                json.loads(
                    codex_json.request("critic", "Review it", {}, {}, archive, 10)
                )
                == {}
            )
            assert (archive / "answer.json").read_bytes() == b"{}"
