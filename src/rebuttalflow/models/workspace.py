from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class Record(BaseModel):
    model_config = ConfigDict(
        extra="forbid", allow_inf_nan=False, validate_assignment=True
    )


Key = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")]
Venue = Literal["iclr", "neurips", "icml", "cvpr", "acl", "custom"]
PRESETS = {
    "iclr": 5000,
    "neurips": 5000,
    "icml": 5000,
    "cvpr": 5000,
    "acl": 9500,
    "custom": 5000,
}


class WorkspaceConfig(Record):
    schema_version: Literal["2.0"] = "2.0"
    project_name: str
    venue: Venue = "custom"
    char_limit: int = Field(default=5000, gt=0)
    common_char_limit: int = Field(default=5000, gt=0)
    frozen_pdf_path: str | None = None
    anonymous: bool = True
    forbidden_terms: list[str] = Field(default_factory=list)
    submission_date: date | None = None
    deadline: datetime | None = None
    rating_scale: Literal[5, 10] = 10
    default_agent: Literal["claude", "codex", "none"] = "none"
