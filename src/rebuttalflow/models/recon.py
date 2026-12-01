from datetime import date
from typing import Literal

from pydantic import Field

from rebuttalflow.models.workspace import Key, Record


class ReferenceRecon(Record):
    ref_id: Key
    mentioned_by: list[Key] = Field(default_factory=list)
    query_title: str
    canonical_title: str | None = None
    authors: list[str] = Field(default_factory=list)
    first_public_date: date | None = None
    year: int | None = None
    venue: str | None = None
    arxiv_id: str | None = None
    url: str | None = None
    abstract: str | None = None
    is_contemporaneous: bool = False
    repo_url: str | None = None
    repo_stars: int | None = None
    repo_updated_at: str | None = None
    has_public_code: bool = False
    key_metrics_note: str | None = None
    differentiation_note: str | None = None
    fetch_status: Literal["fetched", "partial", "manual", "not_found"] = "manual"
