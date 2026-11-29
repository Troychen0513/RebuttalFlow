"""Bounded contracts for the synthetic Codex exercise, never live approvals."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

DEMO_FORUM = "REBUTTALFLOW-SYNTHETIC-CODEX-ONLY"
DEMO_ACTOR = "human:codex-demo-fixture"
Text = Annotated[str, Field(min_length=1, max_length=6000, pattern=r"\S")]
Key = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")]


class Design(BaseModel, extra="forbid"):
    key: Key
    hypothesis: Text
    design: Text
    arms: list[Key] = Field(min_length=2, max_length=6)
    conditions: list[Key] = Field(min_length=1, max_length=6)
    metrics: list[Key] = Field(min_length=1, max_length=4)
    seeds: list[Annotated[int, Field(ge=0, le=2147483647, strict=True)]] = Field(
        min_length=3, max_length=3
    )

    @model_validator(mode="after")
    def distinct_axes(self) -> "Design":
        for values in (self.arms, self.conditions, self.metrics, self.seeds):
            if len(values) != len(set(values)):
                raise ValueError("Duplicate axis label or seed")
        return self


class Routing(BaseModel, extra="forbid"):
    id: str = Field(pattern=r"^R[123]-Q[0-9]{2}$")
    summary: Text
    route: Literal["empirical", "writing", "clarification"]
    plan: Key | None


class Study(BaseModel, extra="forbid"):
    issues: list[Routing] = Field(min_length=23, max_length=23)
    plans: list[Design] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def linked(self) -> "Study":
        keys = {p.key for p in self.plans}
        if (
            len(keys) != len(self.plans)
            or len({i.id for i in self.issues}) != len(self.issues)
            or {i.plan for i in self.issues if i.route == "empirical"} != keys
            or any(i.plan is not None for i in self.issues if i.route != "empirical")
        ):
            raise ValueError(
                "Every issue must be unique; each empirical issue must link an existing plan, and every plan must be used"
            )
        return self


class Implementation(BaseModel, extra="forbid"):
    source: str = Field(min_length=1, max_length=64000)


class Letter(BaseModel, extra="forbid"):
    text: str = Field(min_length=1, max_length=9500)


class Verdict(BaseModel, extra="forbid"):
    verdict: Literal["accept", "revise"]
    coverage: Text
    evidence: Text
    tone_and_limits: Text
    feedback: Text
