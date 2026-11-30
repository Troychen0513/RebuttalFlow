"""Drive a private, snapshot-pinned, design-only response through local preflight."""

from collections.abc import Callable
from typing import Any

from rebuttalflow.controller.approval_ctrl import Approvals
from rebuttalflow.controller.author_routes import reviewed_routes
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.reviews import Reviews
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.controller.workflow_ctrl import WorkflowControl
from rebuttalflow.models.config import PROPOSAL_LABELS, ProposalAgent
from rebuttalflow.orchestrator.review_flow import review_block
from rebuttalflow.orchestrator.workflow import WorkflowRunner
from rebuttalflow.outer_loop.drafting.author_review import official_context
from rebuttalflow.outer_loop.linters import check, preview

Confirm = Callable[[str, object], None]


def pause(
    reason: str,
    hint: str = "Inspect the private workspace and rerun the original review command.",
) -> StateError:
    return StateError("author_forum_paused", "review", reason, hint, 5)


def run_author_forum(
    p: Project,
    forum: str,
    actor: str,
    sync: Callable[[], object],
    confirm: Confirm,
    submit_preview: Callable[[Project, str], dict[str, Any]],
    *,
    adapter: ProposalAgent = "codex",
) -> dict[str, Any]:
    if not actor.startswith("human:") or not actor[6:].strip():
        raise pause("Supply your own --actor human:NAME for the human review gates")
    flow = WorkflowRunner(p, Intent("controller", "Design-only author forum response"))
    root = p.workspace.project_dir
    if any((parent / ".git").exists() for parent in (root, *root.parents)):
        raise pause(
            "Keep private reviews outside Git; choose a new private --project-dir"
        )
    if not root.exists():
        root.mkdir(mode=0o700, parents=True, exist_ok=False)
        p.init(forum_id=forum)
        flow.ctrl.checkpoint(
            author_forum=forum, author_adapter=adapter, response_only=True
        )
    elif not p.workspace.log.is_file():
        raise pause(
            "Use a NEW private --project-dir, outside the paper and its Git repository"
        )
    s = flow.ctrl.view()
    wf = s.research.workflow
    if (
        wf.author_forum != forum
        or not wf.response_only
        or p.validate_config().openreview.forum_id != forum
        or s.research.builds
        or s.tasks.items
        or s.runs.items
    ):
        raise pause(
            "Not a design-only workspace for this forum; use a new --project-dir"
        )
    if (wf.author_adapter or "codex") != adapter:
        raise pause(
            "This workspace is bound to a different agent; use a new --project-dir"
        )
    if not wf.author_snapshot and (
        not s.outer.reviews or not s.outer.reviews[-1].reviewers
    ):
        try:
            sync()  # The read-only author session closes before any model call.
        except StateError as exc:
            # These reader diagnostics contain only fixed labels and HTTP status.
            # Do not persist arbitrary SDK exceptions, URLs or response bodies.
            if exc.code in {
                "author_login_http",
                "author_login_network",
                "author_login_cancelled",
                "author_login_failed",
                "openreview_challenge",
                "openreview_access_denied",
                "fetch_failed",
            }:
                flow.ctrl.checkpoint(
                    stage="ingestion", next_action=f"{exc.code}: {exc.reason}"
                )
            raise
    bundle = official_context(p)
    snap = bundle["snapshot_id"]
    with flow.ctrl.exclusive():
        wf = flow.ctrl.view().research.workflow
        if (wf.author_adapter or "codex") != adapter:
            raise pause(
                "This workspace is bound to a different agent; use a new --project-dir"
            )
        if wf.author_snapshot and wf.author_snapshot != snap:
            raise pause(
                "Reviews changed since consent; start a fresh private workspace"
            )
        if not wf.author_snapshot:
            label = PROPOSAL_LABELS[adapter]
            confirm(
                f"Authorize sending these review fields and derived drafts to external {label} "
                f"(up to {1 + 4 * len(bundle['official'])} worker dispatches), under your venue's confidentiality rules?",
                {n["alias"]: n["fields"] for n in bundle["official"]},
            )
            WorkflowControl(
                p,
                Intent(
                    actor,
                    f"Authorized external {label} for the displayed official review fields",
                ),
            ).checkpoint(author_snapshot=snap, author_adapter=adapter)
    try:
        flow.execute(author_snapshot=snap, response_only=True)
    except StateError as exc:
        s = flow.ctrl.view()
        if exc.exit_code != 5 or s.research.workflow.stage != "confirm":
            raise
        pending = [
            i
            for i in s.issues.items.values()
            if not i.human_confirmed and i.status == "triaged"
        ]
        if not pending:
            raise
        confirm(
            "Confirm these review anchors and proposed designs (no experiments will run)?",
            [
                {
                    "id": i.id,
                    "version": i.version,
                    "quote": i.original_quote,
                    "concern": i.summary,
                    "strategy": i.response_strategy,
                }
                for i in pending
            ],
        )
        for i in pending:
            Reviews(p).confirm(
                i.id, i.version, actor, "Reviewed issue and proposed strategy"
            )
        flow.execute(resume=True, author_snapshot=snap)
    approvals = Approvals(p, check)
    approvals.retire_expired_previews()
    for block, d in flow.ctrl.view().outer.drafts.items():
        if not d.approval_id:
            result = review_block(p, block, 1, 2, flow.intent)
            if result["verdict"] != "accept":
                raise pause(
                    f"Critic requests changes to {block} after bounded review. Inspect audits/ and drafts/; no submission authorized."
                )
    try:
        material = preview(p)
    except StateError as exc:
        if exc.code == "audit_required":
            flow.ctrl.checkpoint(
                stage="audit", status="blocked", next_action=exc.suggestion
            )
        raise
    routes = reviewed_routes(p, snap)
    if routes:
        limit, targets = routes
        confirm(
            "Verify these literal invitation targets, visibility groups and character limit against the venue rules?",
            {
                "character_limit": limit,
                "targets": {k: v.model_dump() for k, v in targets.items()},
            },
        )
        reviewed_routes(p, snap, accepted=routes)
    receipts = []
    for block, d in flow.ctrl.view().outer.drafts.items():
        aid = d.approval_id
        if not aid:
            reason = "Human reviewed the exact response and routing for dry-run only"
            try:
                ticket = approvals.create(block, actor, reason, 60, dry_run=True)
            except StateError as exc:
                flow.ctrl.checkpoint(
                    stage="preview",
                    status="paused",
                    next_action=f"Local preview ready; submission preflight blocked: {exc.reason}",
                )
                raise pause(
                    exc.reason,
                    "Drafts and Critic reports are saved. Inspect rebuttal preview and .rebuttal/raw_reviews; verify venue.character_limit, venue.verified_by_human and openreview.targets in .rebuttal/config.yaml before rerunning. Never invent a missing invitation.",
                ) from exc
            confirm(
                "Approve this exact note for a LOCAL submission dry-run only?",
                {
                    "content_hash": ticket.content_hash,
                    "pdf_hash": ticket.pdf_hash,
                    "payload": ticket.payload.model_dump(),
                },
            )
            aid = approvals.create(
                block, actor, reason, 60, reviewed=ticket
            ).approval_id
        receipts.append(submit_preview(p, aid))
    flow.ctrl.checkpoint(
        stage="preview",
        status="complete",
        next_action="Dry-run only. No OpenReview write.",
    )
    return {
        "project": str(root),
        "adapter": adapter,
        "snapshot": snap,
        "preview": material,
        "submissions": receipts,
        "experiments_run": 0,
        "pdf_builds": 0,
        "posted": 0,
    }
