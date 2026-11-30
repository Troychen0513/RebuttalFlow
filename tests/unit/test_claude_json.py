import json
import subprocess
import sys
from pathlib import Path

import pytest

from rebuttalflow.adapters import claude_json
from rebuttalflow.adapters.process import environment
from rebuttalflow.models.config import AgentsConfig


@pytest.mark.parametrize(
    "overrides",
    [
        {},
        {"is_error": True},
        {"subtype": "error_max_turns"},
        {"structured_output": None},
        {"permission_denials": [{"tool_name": "Bash"}]},
    ],
)
def test_claude_proposal_contract(tmp_path, monkeypatch, overrides):
    archive = tmp_path / "dispatch"
    archive.mkdir()
    monkeypatch.setattr(claude_json, "binary", lambda: Path("/trusted/claude"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "dedicated-token")
    monkeypatch.setenv("OPENREVIEW_PUBLISHER_TOKEN", "must-not-inherit")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "must-not-inherit")

    def launch(args, cwd, log, timeout, *, prefixes, extra, credentials, stdin_path):
        env = environment(cwd, prefixes, credentials) | extra
        assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "dedicated-token"
        assert (
            "OPENREVIEW_PUBLISHER_TOKEN" not in env and "ANTHROPIC_BASE_URL" not in env
        )
        assert args[0] == "/usr/bin/sandbox-exec"
        assert args[args.index("--tools") + 1] == ""
        assert "--safe-mode" in args and "--strict-mcp-config" in args
        assert "--no-session-persistence" in args
        assert "private prose" in stdin_path.read_text() and "private prose" not in args
        assert not list(cwd.iterdir())
        (log / "stdout.log").write_text(
            json.dumps(
                {
                    "type": "result",
                    "subtype": "success",
                    "is_error": False,
                    "structured_output": {"text": "proposal"},
                    **overrides,
                }
            )
        )
        return 0, "succeeded"

    monkeypatch.setattr(claude_json, "launch", launch)
    if overrides:
        with pytest.raises(ValueError, match="structured proposal"):
            claude_json.request("author", "Draft", "private prose", {}, archive, 10)
        assert not (archive / "answer.json").exists()
    else:
        raw = claude_json.request("author", "Draft", "private prose", {}, archive, 10)
        assert json.loads(raw) == {"text": "proposal"}
        assert (archive / "answer.json").read_text() == raw


def test_requires_explicit_single_claude_credential(monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(ValueError, match="exactly one"):
        claude_json.credential()
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "token")
    assert claude_json.credential() == "CLAUDE_CODE_OAUTH_TOKEN"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "key")
    with pytest.raises(ValueError, match="exactly one"):
        claude_json.credential()


def test_legacy_rehearsal_config_still_loads():
    cfg = AgentsConfig.model_validate({"codex_mode": "synthetic_rehearsal"})
    assert cfg.worker_mode == "synthetic_rehearsal"
    assert AgentsConfig.model_validate(cfg.model_dump()) == cfg


@pytest.mark.skipif(sys.platform != "darwin", reason="Seatbelt integration")
def test_claude_sandbox_blocks_files_outside_its_scratch(tmp_path):
    secret = tmp_path / "private.txt"
    secret.write_text("canary")
    work = (tmp_path / "worker").resolve()
    work.mkdir()
    public = work / "allowed.txt"
    public.write_text("working")

    def run(exe, *args):
        return subprocess.run(
            [*claude_json.sandbox(Path(exe), work), *map(str, args)],
            cwd=work,
            env={},
            capture_output=True,
            check=False,
        )

    assert run("/bin/cat", public).stdout == b"working"
    assert run("/bin/cat", secret).returncode != 0
    assert run("/bin/cp", public, secret).returncode != 0
    assert secret.read_text() == "canary"
