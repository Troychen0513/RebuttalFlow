"""Select the author-facing narrative, never the whole forum, for external review."""

from typing import Any

from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.reviews import Reviews

NARRATIVE = {
    "claims_and_evidence",
    "methods_and_evaluation_criteria",
    "experimental_designs_or_analyses",
    "theoretical_claims",
    "relation_to_broader_scientific_literature",
    "other_strengths_and_weaknesses",
    "clarity_of_exposition",
    "questions_and_suggestions_for_rebuttal",
    "additional_feedback",
    "summary",
    "summary_of_the_paper",
    "paper_summary",
    "strengths",
    "weaknesses",
    "strengths_and_weaknesses",
    "questions",
    "questions_for_the_authors",
    "limitations",
    "review",
    "main_review",
    "comments",
    "comments_to_authors",
    "soundness_justification",
    "justification_of_the_rating",
    "suggestions_for_improvement",
}


def official_context(project: Project) -> dict[str, Any]:
    entry, raw = Reviews(project).raw(dry_run=True)
    notes = []
    size = 0
    for idx, note in enumerate(sorted(raw.reviews, key=lambda n: n["id"]), 1):
        fields: dict[str, list[str]] = {}
        for name, value in note["content"].items():
            key = "_".join(name.lower().split())
            if key not in NARRATIVE:
                continue
            if isinstance(value, dict):
                if "readers" in value or "nonreaders" in value:
                    continue
                value = value.get("value")
            lines = value if isinstance(value, list) else [value]
            texts = [v for v in lines if isinstance(v, str) and v.strip()]
            if texts:
                fields[key] = texts
                size += sum(map(len, texts))
        if not fields:
            raise StateError(
                "missing_review_text",
                note["id"],
                "No supported author-facing narrative fields",
                "Inspect review show locally; do not forward unknown fields.",
                5,
            )
        notes.append(
            {
                "alias": f"R{idx}",
                "id": note["id"],
                "target": entry.reviewers[note["id"]],
                "fields": fields,
            }
        )
    if (
        entry.source != "openreview-author-v2"
        or not 1 <= len(notes) <= 12
        or len({n["target"] for n in notes}) != len(notes)
        or size > 120000
    ):
        raise StateError(
            "unsupported_review_set",
            "reviews",
            "Expected 1-12 distinct official author-visible reviewers and at most 120000 narrative characters",
            "Check account, review invitation and snapshot before involving an external agent.",
            5,
        )
    return {"snapshot_id": entry.snapshot_id, "official": notes}
