"""Proposal contracts for actual review text, not synthetic measurements."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

Text = Annotated[str, Field(pattern=r"\S", max_length=8000)]


class ExperimentDesign(BaseModel, extra="forbid"):
    hypothesis: Text
    data_and_controls: Text
    procedure: Text
    metric_and_decision_rule: Text


class Concern(BaseModel, extra="forbid"):
    reviewer: Text
    quote: Text
    summary: Text
    route: Literal["empirical", "clarification", "writing"]
    response_strategy: Text
    experiment: ExperimentDesign | None

    @model_validator(mode="after")
    def planned(self) -> "Concern":
        if (self.route == "empirical") != (self.experiment is not None):
            raise ValueError("Supply a proposed experiment only for empirical concerns")
        return self


class ReviewPlan(BaseModel, extra="forbid"):
    concerns: list[Concern] = Field(min_length=1, max_length=100)


class Reply(BaseModel, extra="forbid"):
    text: str = Field(min_length=1, max_length=64000, pattern=r"\S")
