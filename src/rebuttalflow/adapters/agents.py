import os
import shutil
from pathlib import Path
from typing import Protocol

from rebuttalflow.adapters.process import launch
from rebuttalflow.adapters.rehearsal import dispatch_rehearsal
from rebuttalflow.models.config import AdapterName, AgentsConfig, ProposalAgent


class AgentAdapter(Protocol):
    def execute(
        self, config: AgentsConfig, cwd: Path, archive: Path
    ) -> tuple[int | None, str]: ...


def executable(config: AgentsConfig, name: AdapterName, cwd: Path) -> str:
    binary = config.binaries.get(name, "")
    if binary not in config.allowed_binaries or (
        "/" in binary and not Path(binary).is_absolute()
    ):
        raise ValueError(f"{name}: executable is not explicitly allowlisted")
    search = os.pathsep.join(d for d in os.get_exec_path() if Path(d).is_absolute())
    resolved = shutil.which(binary, path=search)
    if not resolved or Path(resolved).resolve().is_relative_to(cwd):
        raise ValueError(f"{name}: missing or worktree-local executable")
    return resolved


class CliAdapter:
    name: AdapterName
    credentials: tuple[str, ...] = ()

    def arguments(self, bundle: Path) -> list[str]:
        return [str(bundle)]

    def execute(
        self, config: AgentsConfig, cwd: Path, archive: Path
    ) -> tuple[int | None, str]:
        try:
            binary = executable(config, self.name, cwd)
        except ValueError as exc:
            (archive / "stdout.log").touch(exist_ok=False)
            (archive / "stderr.log").write_text(str(exc))
            return None, "failed"
        return launch(
            [binary, *self.arguments(archive / "context.json")],
            cwd,
            archive,
            config.timeout_seconds,
            prefixes=config.scrub_prefixes,
            credentials=self.credentials,
            extra={},
        )


class RehearsalCliAdapter(CliAdapter):
    name: ProposalAgent

    def execute(
        self, config: AgentsConfig, cwd: Path, archive: Path
    ) -> tuple[int | None, str]:
        if config.worker_mode == "synthetic_rehearsal":
            return dispatch_rehearsal(config, cwd, archive, self.name)
        return super().execute(config, cwd, archive)


class ClaudeCodeAdapter(RehearsalCliAdapter):
    name = "claude_code"
    credentials = ("ANTHROPIC_API_KEY",)

    def arguments(self, bundle: Path) -> list[str]:
        return [
            "--print",
            "--no-session-persistence",
            "--permission-mode",
            "acceptEdits",
            bundle.read_text(),
        ]


class CodexAdapter(RehearsalCliAdapter):
    name = "codex"
    credentials = ("CODEX_API_KEY",)

    def arguments(self, bundle: Path) -> list[str]:
        return [
            "exec",
            "--sandbox",
            "workspace-write",
            "--ephemeral",
            bundle.read_text(),
        ]


class MockAgentAdapter(CliAdapter):
    name: AdapterName = "mock"


class ManualHandoffAdapter:
    def execute(
        self, config: AgentsConfig, cwd: Path, archive: Path
    ) -> tuple[None, str]:
        (archive / "stdout.log").write_text(
            "Context exported. No agent process was started.\n"
        )
        (archive / "stderr.log").touch(exist_ok=False)
        return None, "succeeded"


ADAPTERS: dict[AdapterName, AgentAdapter] = {
    "claude_code": ClaudeCodeAdapter(),
    "codex": CodexAdapter(),
    "mock": MockAgentAdapter(),
    "manual": ManualHandoffAdapter(),
}
