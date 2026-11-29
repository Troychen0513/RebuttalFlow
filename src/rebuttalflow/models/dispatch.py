from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field


class AgentDispatchRecord(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    dispatch_id: str = Field(pattern="^dispatch_[a-f0-9]{32}$")
    role: Literal["triage", "coding", "repair", "author", "critic"]
    adapter: Literal["claude_code", "codex", "manual", "mock"]
    target_entity_type: Literal["task", "workflow"] = "task"
    target_entity_id: str
    working_dir: str
    context_bundle_path: str
    expected_output_path: str
    started_at: AwareDatetime
    finished_at: AwareDatetime
    exit_code: int | None
    status: Literal["succeeded", "failed", "timed_out", "rejected_by_guard"]
    diff_summary: list[str]
    guard_violations: list[str]
    proposal_sha256: str | None = None
