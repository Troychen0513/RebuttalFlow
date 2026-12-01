from typing import Annotated, Literal

from pydantic import BaseModel, Field

Text = Annotated[str, Field(pattern=r"\S")]
Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")]


class IssueCluster(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    cluster_id: Id
    title: Text
    summary: Text
    issue_ids: list[Text] = Field(min_length=1)
    shared_context: Text | None = None
    status: Literal["proposed", "confirmed", "merged", "split", "archived"] = "proposed"
    human_confirmed: bool = False
    version: int = Field(default=1, ge=1, strict=True)
