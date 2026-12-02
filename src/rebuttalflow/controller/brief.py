from datetime import UTC, datetime
from typing import Literal

from rebuttalflow.controller.battle_map import leverage
from rebuttalflow.controller.project import Project
from rebuttalflow.models.workspace import scale_spec
from rebuttalflow.state.staleness import stale as stale_drafts

# UTF-8 payload budgets, not tokenizer counts. Keep room for all six headings.
SECTION_BYTES = {
    "Project": 200,
    "Reviewers": 850,
    "Open": 430,
    "Metrics": 420,
    "Recon": 180,
    "Feedback": 320,
}


def clip(s: str, size: int) -> str:
    raw = s.encode()
    return s if len(raw) <= size else raw[: size - 3].decode(errors="ignore") + "..."


def _countdown(deadline: datetime) -> str:
    remaining = (
        deadline.replace(tzinfo=deadline.tzinfo or UTC) - datetime.now(UTC)
    ).total_seconds()
    if not remaining:
        return "due now"
    hours, minutes = divmod(int(abs(remaining)) // 60, 60)
    days, hours = divmod(hours, 24)
    if days:
        duration = f"{days}d {hours}h"
    elif hours:
        duration = f"{hours}h {minutes}m"
    else:
        duration = f"{minutes}m" if minutes else "<1m"
    return f"{duration} {'left' if remaining > 0 else 'overdue'}"


def brief(
    p: Project, reviewer: str | None, fmt: Literal["markdown", "json"]
) -> str | dict[str, str]:
    s, c = p.read(), p.config()
    scales = s.review.scales if s.review and s.review.scales else c
    rating, confidence = (
        scale_spec(scales.rating_scale),
        scale_spec(scales.confidence_scale),
    )
    reviewers = (
        sorted(
            s.review.reviewers,
            key=lambda r: (-leverage(r, scales), r.reviewer_id),
        )
        if s.review
        else []
    )
    if reviewer and reviewer not in {r.reviewer_id for r in reviewers}:
        raise ValueError("Unknown reviewer")
    targets = {reviewer, "common"} if reviewer else None
    drafts, metrics, refs = s.drafts, s.metrics, s.refs
    issues = sorted(
        (i for i in s.issues.values() if not reviewer or i.reviewer_id == reviewer),
        key=lambda i: (-i.roi_score, i.id),
    )
    if targets:
        drafts = {key: draft for key, draft in drafts.items() if key in targets}
        metric_ids = {key for issue in issues for key in issue.metric_ids} | {
            key for draft in drafts.values() for key in draft.bound_metric_ids
        }
        metrics = {key: card for key, card in metrics.items() if key in metric_ids}
        ref_ids = {key for issue in issues for key in issue.ref_ids}
        owners = {reviewer, *(issue.id for issue in issues)}
        refs = {
            key: ref
            for key, ref in refs.items()
            if key in ref_ids or owners.intersection(ref.mentioned_by)
        }
    pending = [i for i in issues if i.status not in {"deferred", "ready"}]
    common = s.drafts.get("common")
    common_count = common.char_count if common else 0
    overview = [
        f"common {common_count}/{c.common_char_limit} ({c.common_char_limit - common_count:+} left)"
    ]
    reviewer_rows = []
    for r in reviewers:
        if reviewer and r.reviewer_id != reviewer:
            continue
        d = s.drafts.get(r.reviewer_id)
        n = d.char_count if d else 0
        stance = next(
            (
                i.stance_note
                for i in reversed(list(s.issues.values()))
                if i.reviewer_id == r.reviewer_id and i.stance_note
            ),
            "-",
        )
        reviewer_rows.append(
            (
                f"{r.reviewer_id} rating {rating.display(r.rating, r.raw_rating)} "
                f"confidence {confidence.display(r.confidence, r.raw_confidence)} "
                f"{r.flip_leverage} {n}/{c.char_limit} ({c.char_limit - n:+} left)"
                + (
                    f" {nf} follow-up(s)"
                    if (
                        nf := sum(
                            f.reviewer_id == r.reviewer_id for f in s.followups.values()
                        )
                    )
                    else ""
                ),
                stance,
            )
        )
    # Reserve every reviewer's budget first, then divide spare space between stances.
    fixed = len(overview[0].encode()) + sum(
        len(row.encode()) + 3 for row, _ in reviewer_rows
    )
    per_stance = min(
        120, (SECTION_BYTES["Reviewers"] - fixed) // max(1, len(reviewer_rows))
    )
    overview.extend(
        row + (" " + clip(stance, per_stance) if per_stance >= 4 else "")
        for row, stance in reviewer_rows
    )
    stale = [f"{k}:{','.join(reasons)}" for k, reasons in stale_drafts(drafts).items()]
    movements = [
        f"{m.metric_id}.{k}:{v}->{m.scalars.get(k, 'missing')}"
        for m in metrics.values()
        for k, v in m.previous_scalars.items()
        if v != m.scalars.get(k)
    ]
    comments = [
        a
        for a in s.comments.values()
        if a.status == "open" and (targets is None or a.target in targets)
    ]
    threats = [
        f.target
        for f in s.redteam.values()
        if not f.resolved
        and f.severity == "dealbreaker"
        and (targets is None or f.target in targets)
    ]
    due = f"{c.deadline} ({_countdown(c.deadline)})" if c.deadline else "-"
    summaries = {
        "Project": f"{c.venue} due:{due} ready:{sum(i.status == 'ready' for i in issues)}/{len(issues)} PDF:{c.frozen_pdf_path or '-'}",
        "Reviewers": "; ".join(overview) or "-",
        "Open": "; ".join(
            f"{i.id} {i.roi_score:g} {i.action_type} {i.overlap_group or '-'}"
            for i in pending
        )
        or "-",
        "Metrics": "; ".join(
            [
                *stale[:1],
                *movements[:1],
                *stale[1:],
                *(f"{m.metric_id}:{m.claim_direction}" for m in metrics.values()),
            ]
        )
        or "-",
        "Recon": f"{sum(r.fetch_status == 'fetched' for r in refs.values())}/{len(refs)} fetched; compare: "
        + ",".join(r.ref_id for r in refs.values() if not r.differentiation_note),
        "Feedback": f"{len(comments)} open {comments[0].instruction[:20] if comments else ''}; dealbreakers:{','.join(threats) or '-'}; next: "
        + ", ".join(
            (
                (["review drift"] if stale else [])
                + (["address feedback"] if comments or threats else [])
                + [i.id for i in pending[:3]]
            )[:3]
            or ["preflight"]
        ),
    }
    compact = {k: clip(v, SECTION_BYTES[k]) for k, v in summaries.items()}
    return (
        compact
        if fmt == "json"
        else "\n".join(f"**{k}**: {v}" for k, v in compact.items())
    )
