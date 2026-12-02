from collections import defaultdict
from typing import Any, TypedDict

from rebuttalflow.controller.project import Changes, Project, Projection
from rebuttalflow.models.issue import Issue, IssueInput, IssueStatus
from rebuttalflow.models.review import ReviewerProfile
from rebuttalflow.models.workspace import ReviewScales, scale_spec

EFFORT = {
    "pdf_refute": 0.5,
    "clarify": 1.0,
    "citation_diff": 1.2,
    "limitation": 0.8,
    "experiment": 2.5,
}
SEVERITY = {"must_win": 2.0, "high": 1.5, "normal": 1.0, "low": 0.6}


class CoverageRow(TypedDict):
    id: str
    reviewer_id: str
    summary: str
    status: IssueStatus
    reply_targets: list[str]
    stance_note: str | None


def drafted_targets(state: Projection) -> dict[str, list[str]]:
    targets: dict[str, list[str]] = defaultdict(list)
    for target, draft in sorted(state.drafts.items()):
        if draft.rendered_text.strip():
            for issue_id in dict.fromkeys(draft.issue_ids):
                targets[issue_id].append(target)
    return dict(targets)


def coverage_rows(state: Projection) -> list[CoverageRow]:
    targets = drafted_targets(state)
    return [
        CoverageRow(
            id=issue.id,
            reviewer_id=issue.reviewer_id,
            summary=issue.summary,
            status=issue.status,
            reply_targets=targets.get(issue.id, []),
            stance_note=issue.stance_note,
        )
        for issue in sorted(
            state.issues.values(),
            key=lambda item: (item.reviewer_id, -item.roi_score, item.id),
        )
    ]


def leverage(r: ReviewerProfile, scales: ReviewScales) -> float:
    if r.flip_leverage == "high":
        return 1.5
    if r.flip_leverage == "low":
        return 0.6
    if r.rating is not None and r.confidence is not None:
        scale = scales.rating_scale
        negative = (
            r.rating <= scale * 0.4
            if isinstance(scale, int) and scale in (5, 10)
            else scale_spec(scale).position(r.rating) <= 1 / 3
        )
        if (
            negative
            and scale_spec(scales.confidence_scale).position(r.confidence) >= 0.75
        ):
            return 1.2
    return 1.0


class ReviewerScore(TypedDict):
    reviewer_id: str
    leverage: float
    priority_weight: float


def groups(s: Projection, config: ReviewScales) -> list[dict[str, Any]]:
    scales = s.review.scales if s.review and s.review.scales else config
    profiles = {r.reviewer_id: r for r in s.review.reviewers} if s.review else {}
    buckets: dict[tuple[str, str, bool], list[Issue]] = defaultdict(list)
    for i in s.issues.values():
        buckets[i.overlap_group or i.id, i.action_type, i.status == "deferred"].append(
            i
        )
    rows = []
    for (group, action, deferred), items in buckets.items():
        priorities: dict[str, float] = {}
        for issue in items:
            priorities[issue.reviewer_id] = max(
                priorities.get(issue.reviewer_id, 0.0), SEVERITY[issue.priority]
            )
        reviewers = sorted(priorities)
        inputs = [
            ReviewerScore(
                reviewer_id=reviewer,
                leverage=leverage(profiles[reviewer], scales),
                priority_weight=priorities[reviewer],
            )
            for reviewer in reviewers
        ]
        effort = EFFORT[action]
        score = sum(row["leverage"] * row["priority_weight"] for row in inputs) / effort
        rows.append(
            {
                "group": group,
                "action_type": action,
                "roi_score": round(score, 3),
                "score_inputs": {"reviewers": inputs, "effort_weight": effort},
                "reviewers": reviewers,
                "issues": sorted(i.id for i in items),
                "deferred": deferred,
                "shared_or_borderline": len(reviewers) >= 2
                or any(profiles[r].flip_leverage == "high" for r in reviewers),
                "pdf_anchors": sorted({i.pdf_anchor for i in items if i.pdf_anchor}),
                "ref_ids": sorted({ref for i in items for ref in i.ref_ids}),
                "task_brief": "; ".join(dict.fromkeys(i.summary for i in items))
                if action == "experiment"
                else None,
            }
        )
    return sorted(rows, key=lambda r: (-r["roi_score"], r["group"], r["action_type"]))


def battle_map(s: Projection, config: ReviewScales) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = {
        k: [] for k in ("pdf_refute", "experiments", "citation_clarify", "boundaries")
    }
    for row in groups(s, config):
        action = row["action_type"]
        bucket = (
            "boundaries"
            if row["deferred"]
            or action == "limitation"
            or action == "experiment"
            and not row["shared_or_borderline"]
            else {"pdf_refute": "pdf_refute", "experiment": "experiments"}.get(
                action, "citation_clarify"
            )
        )
        result[bucket].append(row)
    return result


def upsert(project: Project, issues: list[IssueInput]) -> dict[str, float]:
    def update(s: Projection) -> Changes:
        if not s.review:
            raise ValueError("Import reviews at init first")
        if len({i.id for i in issues}) != len(issues):
            raise ValueError("Duplicate issue ID")
        merged = dict(s.issues)
        known = {r.reviewer_id for r in s.review.reviewers}
        for input_issue in issues:
            old = merged.get(input_issue.id)
            fields = input_issue.model_dump(exclude_unset=True)
            issue = Issue.model_validate(
                {**(old.model_dump() if old else {}), **fields}
            )
            if issue.reviewer_id not in known:
                raise ValueError("Unknown reviewer")
            if (
                set(issue.metric_ids) - s.metrics.keys()
                or set(issue.ref_ids) - s.refs.keys()
            ):
                raise ValueError("Unknown metric or reference")
            merged[issue.id] = issue
        ranked = groups(s.model_copy(update={"issues": merged}), project.config())
        scores = {key: r["roi_score"] for r in ranked for key in r["issues"]}
        changed = {
            k: v.model_copy(update={"roi_score": scores[k]}) for k, v in merged.items()
        }
        return Changes(
            issues={k: v for k, v in changed.items() if s.issues.get(k) != v}
        )

    state = project.transact("upsert_issues", update)
    return {i.id: state.issues[i.id].roi_score for i in issues}
