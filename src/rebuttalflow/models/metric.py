from datetime import datetime
from typing import Literal

from pydantic import Field

from rebuttalflow.models.workspace import Key, Record

Value = str | float | int
Direction = Literal["supports", "weakens", "refutes", "inconclusive"]


class MetricCard(Record):
    metric_id: Key
    title: str
    source_path: str
    source_sha256: str
    linked_issue_ids: list[Key] = Field(default_factory=list)
    columns: list[str]
    rows: list[dict[str, Value]]
    scalars: dict[str, Value]
    scalar_overrides: dict[str, Value] = Field(default_factory=dict)
    previous_scalars: dict[str, Value] = Field(default_factory=dict)
    claim_direction: Direction = "supports"
    previous_direction: Direction | None = None
    markdown_table: str
    updated_at: datetime
