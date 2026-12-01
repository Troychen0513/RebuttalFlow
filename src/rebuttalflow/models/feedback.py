from datetime import datetime
from typing import Literal

from rebuttalflow.models.workspace import Key, Record


class AdvisorComment(Record):
    comment_id: Key
    author: str = "Advisor"
    target: Key
    selected_text: str
    instruction: str
    status: Literal["open", "applied", "dismissed"] = "open"
    created_at: datetime


class RedTeamFinding(Record):
    finding_id: Key
    persona: str
    severity: Literal["dealbreaker", "major", "minor"]
    target: Key
    critique: str
    predicted_score_shift: str | None = None
    resolved: bool = False
