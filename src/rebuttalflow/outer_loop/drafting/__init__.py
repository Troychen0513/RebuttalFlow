import json
from html import escape
from pathlib import Path
from typing import Any

from rebuttalflow.controller.project import Project
from rebuttalflow.controller.responses import Responses
from rebuttalflow.controller.reviews import Reviews, invalid
from rebuttalflow.models.issue import Issue
from rebuttalflow.models.response import DraftInput
from rebuttalflow.outer_loop.triage import proposal


def load_draft(path: Path) -> DraftInput:
    return proposal(path, DraftInput)


def untrusted(text: str) -> str:
    return (
        "<UNTRUSTED_REVIEW_DATA>"
        + escape(text, quote=False)
        + "</UNTRUSTED_REVIEW_DATA>"
    )


def export_issue(issue: Issue) -> dict[str, Any]:
    return {
        **issue.model_dump(mode="json"),
        "original_quote": untrusted(issue.original_quote),
    }


def show_review(
    project: Project, key: str | None, *, dry_run: bool = False
) -> dict[str, Any]:
    entry, data = Reviews(project).raw(dry_run=dry_run)
    notes = [data.forum, *data.reviews, *data.discussion]
    selected = [n for n in notes if key is None or n["id"] == key]
    if not selected:
        raise invalid("note_id", "Note not present in the latest snapshot")
    return {
        "snapshot_id": entry.snapshot_id,
        "notes": [
            {
                "id": n["id"],
                "reviewer": entry.reviewers.get(n["id"]),
                "raw": untrusted(json.dumps(n, ensure_ascii=False)),
            }
            for n in selected
        ],
    }


def context(project: Project, *, dry_run: bool = False) -> dict[str, Any]:
    entry, data, issues, evidence, versions = Responses(project).context(
        dry_run=dry_run
    )
    with project.session(dry_run=dry_run) as state:
        paper = state.research.builds[-1] if state.research.builds else None
        claims = state.research.claims
        response_only = state.research.workflow.response_only
    return {
        "snapshot_id": entry.snapshot_id,
        "reviews": [
            {
                "id": n["id"],
                "reviewer": entry.reviewers[n["id"]],
                "content": untrusted(json.dumps(n["content"], ensure_ascii=False)),
            }
            for n in data.reviews
        ],
        "issues": [export_issue(i) for i in issues],
        "validated_evidence": evidence,
        "block_versions": versions,
        "paper": paper.model_dump(mode="json") if paper else None,
        "response_only": response_only,
        "claims": {k: c.model_dump(mode="json") for k, c in claims.items()},
    }
