from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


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


class ScoreScale(Record):
    min: float
    max: float
    higher_is_better: bool = True
    labels: dict[str, float | None] = Field(default_factory=dict)
    borderline: tuple[float, float] | None = None

    @model_validator(mode="after")
    def valid_bounds(self) -> Self:
        if self.max <= self.min:
            raise ValueError("Scale max must exceed min")
        if self.borderline and not (
            self.min <= self.borderline[0] <= self.borderline[1] <= self.max
        ):
            raise ValueError("Invalid borderline interval")
        for label, value in self.labels.items():
            if not label.strip() or (
                value is not None and not self.min <= value <= self.max
            ):
                raise ValueError("Invalid label or label value outside scale")
        return self

    def position(self, value: float) -> float:
        return ((value - self.min) if self.higher_is_better else (self.max - value)) / (
            self.max - self.min
        )

    def is_borderline(self, value: float) -> bool:
        if self.borderline:
            return self.borderline[0] <= value <= self.borderline[1]
        return 1 / 3 <= self.position(value) <= 2 / 3

    def display(self, value: float | None, raw: str | None) -> str:
        if value is None:
            return raw if raw in self.labels and raw is not None else "-"
        score = (
            f"{value:g}/{self.max:g}"
            if self.min == 1
            else f"{value:g}[{self.min:g}..{self.max:g}]"
        )
        return f"{raw} ({score})" if raw in self.labels else score


Scale = Annotated[int, Field(strict=True, ge=2)] | ScoreScale


def scale_spec(value: Scale) -> ScoreScale:
    if isinstance(value, ScoreScale):
        return value
    # Preserve the established five- and ten-point borderline bands.
    bands: dict[int, tuple[float, float]] = {5: (2, 3.5), 10: (4, 6)}
    return ScoreScale(min=1, max=value, borderline=bands.get(value))


class ReviewScales(Record):
    rating_scale: Scale = 10
    confidence_scale: Scale = 5


class WorkspaceConfig(ReviewScales):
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
    default_agent: Literal["claude", "codex", "none"] = "none"
