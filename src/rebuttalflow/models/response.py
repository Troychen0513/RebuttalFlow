from datetime import datetime

from pydantic import Field

from rebuttalflow.models.workspace import Key, Record


class LockedSpan(Record):
    id: Key
    text: str


class ResponseDraft(Record):
    target: Key
    issue_ids: list[Key] = Field(default_factory=list)
    template_text: str
    rendered_text: str
    char_count: int
    char_limit: int | None = None
    locked_spans: list[LockedSpan] = Field(default_factory=list)
    bound_metric_ids: list[Key] = Field(default_factory=list)
    reviewed_followups: list[Key] = Field(default_factory=list)
    stale_reasons: list[str] = Field(default_factory=list)
    version: int
    updated_at: datetime
