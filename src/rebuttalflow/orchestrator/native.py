from typing import Any, Literal

from rebuttalflow.controller.battle_map import (
    CoverageRow,
    battle_map,
    coverage_rows,
    upsert,
)
from rebuttalflow.controller.brief import brief
from rebuttalflow.controller.feedback import manage
from rebuttalflow.controller.metrics import refresh, save
from rebuttalflow.controller.project import Project
from rebuttalflow.controller.redteam import packet
from rebuttalflow.models.issue import IssueInput
from rebuttalflow.models.metric import Direction, Value
from rebuttalflow.models.response import LockedSpan
from rebuttalflow.outer_loop.drafting.render import render
from rebuttalflow.outer_loop.drafting.share_html import review_key, visible_text
from rebuttalflow.outer_loop.linters import check
from rebuttalflow.outer_loop.recon.store import recon


class WorkspaceTools:
    def __init__(self, project: Project, dry_run: bool = False):
        self.project = project
        self.dry_run = dry_run

    def writable(self) -> None:
        if self.dry_run:
            raise ValueError("This session is read-only")

    def rebuttal_brief(
        self,
        reviewer: str | None = None,
        format: Literal["markdown", "json"] = "markdown",
    ) -> str | dict[str, str]:
        """Restore compact cross-session context; use get_context for untrusted source text."""
        return brief(self.project, reviewer, format)

    def get_context(
        self,
        kind: Literal["reviewer", "discussion", "issue", "metric", "ref", "draft"],
        id: str,
    ) -> Any:
        """Read one reviewer, issue, metric, reference or draft."""
        s = self.project.read()
        records: dict[str, dict[str, Any]] = {
            "reviewer": {r.reviewer_id: r for r in s.review.reviewers}
            if s.review
            else {},
            "discussion": {
                r.reviewer_id: [
                    f for f in s.followups.values() if f.reviewer_id == r.reviewer_id
                ]
                for r in s.review.reviewers
            }
            if s.review
            else {},
            "issue": s.issues,
            "metric": s.metrics,
            "ref": s.refs,
            "draft": s.drafts,
        }
        group = records[kind]
        if id not in group:
            raise ValueError(f"Unknown {kind}: {id}")
        return group[id]

    def upsert_issues(self, issues: list[IssueInput]) -> dict[str, float]:
        """Upsert verbatim concerns and recompute ROI for affected groups."""
        self.writable()
        return upsert(self.project, [IssueInput.model_validate(i) for i in issues])

    def get_battle_map(self) -> dict[str, list[dict[str, Any]]]:
        """Group concerns into four ROI-ranked views."""
        return battle_map(self.project.read(), self.project.config())

    def get_response_coverage(self) -> list[CoverageRow]:
        """List reviewer concerns and the nonempty replies linked to them."""
        return coverage_rows(self.project.read())

    def recon_references(
        self,
        titles: list[str] | None = None,
        issue_links: dict[str, list[str]] | None = None,
        fetch_online: bool = True,
    ) -> Any:
        """Discover read-only reference metadata."""
        self.writable()
        return recon(self.project, titles, issue_links or {}, fetch_online)

    def bind_metric(
        self,
        metric_id: str,
        source_path: str,
        issue_ids: list[str],
        title: str | None = None,
        claim_direction: Direction = "supports",
        scalars: dict[str, Value] | None = None,
    ) -> Any:
        """Bind a project-local CSV or JSON."""
        self.writable()
        return refresh(
            self.project,
            render,
            (metric_id, source_path, issue_ids, title, claim_direction, scalars),
        )

    def sync_metrics(self) -> Any:
        """Refresh changed sources and linked drafts."""
        self.writable()
        return refresh(self.project, render)

    def save_draft(
        self,
        target: str,
        template_text: str,
        issue_ids: list[str] | None = None,
        locked_spans: list[LockedSpan] | None = None,
        expected_version: int | None = None,
    ) -> Any:
        """Save a draft, optionally requiring the version returned by get_context."""
        self.writable()
        draft = save(
            self.project,
            render,
            target,
            template_text,
            issue_ids,
            locked_spans,
            expected_version=expected_version,
        )

        return {"draft": draft, "lint": check(self.project, target)}

    def check_preflight(
        self,
        target: str | None = None,
        candidate_text: str | None = None,
        *,
        no_external_links: bool = False,
    ) -> Any:
        """Check coverage and text safety, or verify a squeeze candidate."""
        return check(
            self.project, target, candidate_text, no_external_links=no_external_links
        )

    def manage_feedback(
        self, action: str = "list", data: dict[str, Any] | None = None
    ) -> Any:
        """List or resolve feedback; prepare and record blinded critiques."""
        data = data or {}
        if action == "prepare_redteam":
            return packet(self.project, str(data.get("persona", "ac")))
        if action != "list":
            self.writable()
        if (
            action == "import"
            and "workspace" in data
            and data["workspace"] != review_key(self.project)
        ):
            raise ValueError("Comments belong to another workspace")
        return manage(self.project, action, data, visible_text)
