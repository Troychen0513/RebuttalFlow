from typing import Annotated, Literal

from pydantic import (
    AliasChoices,
    AwareDatetime,
    BaseModel,
    Field,
    HttpUrl,
    field_validator,
)

Text = Annotated[str, Field(pattern=r"\S")]


class ConfigSection(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"


class VenueConfig(ConfigSection):
    name: Text | None = None
    character_limit: int | None = Field(default=None, gt=0)
    anonymous: bool = True
    allow_external_links: bool = False
    verified_by_human: bool = False


class PublishTarget(ConfigSection):
    invitation: Text
    note_type: Text
    content_field: Text
    signatures: list[Text] = Field(min_length=1)
    readers: list[Text] = Field(min_length=1)
    writers: list[Text] = Field(min_length=1)


class OpenReviewConfig(ConfigSection):
    targets: dict[Text, PublishTarget] = Field(default_factory=dict)
    forum_id: Text | None = None
    api_base: HttpUrl = HttpUrl("https://api2.openreview.net")

    @field_validator("api_base")
    @classmethod
    def credential_free(cls, value: HttpUrl) -> HttpUrl:
        if value.username or value.password or value.query or value.fragment:
            raise ValueError("use a base URL without credentials, query, or fragment")
        return value


class PathsConfig(ConfigSection):
    code_root: Text = "."
    paper_root: Text = "."
    main_tex: Text | None = None
    worktree_root: Text = ".rebuttal/worktrees"


class ResourceConfig(ConfigSection):
    max_gpu_hours: float = Field(default=0, ge=0, allow_inf_nan=False)
    max_wall_time_minutes: int = Field(default=60, gt=0)
    gpu_memory_margin_gb: float = Field(default=0, ge=0, allow_inf_nan=False)
    allowed_gpu_ids: list[Annotated[int, Field(ge=0)]] = Field(default_factory=list)


AdapterName = Literal["claude_code", "codex", "manual", "mock"]
ProposalAgent = Literal["claude_code", "codex"]
PROPOSAL_BINARIES: dict[ProposalAgent, str] = {
    "claude_code": "claude",
    "codex": "codex",
}
PROPOSAL_LABELS: dict[ProposalAgent, str] = {
    "claude_code": "Claude Code",
    "codex": "Codex",
}
Role = Literal["triage", "coding", "repair", "author", "critic"]


def _binaries() -> dict[AdapterName, str]:
    return {adapter: binary for adapter, binary in PROPOSAL_BINARIES.items()}


class AgentsConfig(ConfigSection):
    worker_mode: Literal["workspace", "synthetic_rehearsal"] = Field(
        default="workspace", validation_alias=AliasChoices("worker_mode", "codex_mode")
    )
    default_adapter: AdapterName = "manual"
    roles: dict[Role, AdapterName] = Field(default_factory=dict)
    binaries: dict[AdapterName, Text] = Field(default_factory=_binaries)
    allowed_binaries: list[Text] = Field(
        default_factory=lambda: list(PROPOSAL_BINARIES.values())
    )
    timeout_seconds: float = Field(default=600, gt=0, allow_inf_nan=False)
    scrub_prefixes: list[Text] = Field(default_factory=list)


class ProjectConfig(ConfigSection):
    project_id: Text | None = None
    created_at: AwareDatetime | None = None
    project_name: Text
    agents: AgentsConfig = Field(default_factory=AgentsConfig)
    venue: VenueConfig = Field(default_factory=VenueConfig)
    venue_suggestion: VenueConfig | None = None
    openreview: OpenReviewConfig = Field(default_factory=OpenReviewConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)
    sensitive_paths: list[Text] = Field(default_factory=list)
    resources: ResourceConfig = Field(default_factory=ResourceConfig)
