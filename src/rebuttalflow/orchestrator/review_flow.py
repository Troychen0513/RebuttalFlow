"""Bounded, resumable editorial handoffs. Workers never approve or submit."""

import hashlib
from typing import Any

from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.responses import Responses, review_basis
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.controller.workflow_ctrl import WorkflowControl
from rebuttalflow.models.audit import CriticRecord, Critique
from rebuttalflow.models.response import DraftInput
from rebuttalflow.orchestrator.proposals import proposal
from rebuttalflow.outer_loop.drafting import context
from rebuttalflow.outer_loop.linters import audit


def review_block(
    p: Project, block: str, start: int, rounds: int, intent: Intent
) -> dict[str, Any]:
    ctrl = WorkflowControl(p, intent)
    if intent.dry:
        with p.session(dry_run=True) as s:
            if block not in s.outer.drafts:
                raise StateError(
                    "not_found",
                    block,
                    "Unknown response block",
                    "Register a draft first.",
                    2,
                )
        return {"block": block, "max_rounds": rounds, "dry_run": True}
    with ctrl.exclusive():
        while True:
            s = ctrl.view()
            draft = s.outer.drafts.get(block)
            if (
                not draft
                or draft.approval_id
                or not 1 <= draft.version - start + 1 <= rounds <= 3
            ):
                raise StateError(
                    "stale_review",
                    block,
                    "Draft outside editable review window",
                    "Start at the registered draft version, with 1 to 3 rounds.",
                    3,
                )
            turn = draft.version - start + 1
            bundle = context(p)
            sha = "sha256:" + hashlib.sha256(draft.text.encode()).hexdigest()
            pins = {
                "block_id": block,
                "version": draft.version,
                "content_hash": sha,
                "pdf_hash": draft.pdf_hash,
            }
            basis = review_basis(s, block)
            key = f"review:{block}:v{draft.version}:{basis}"
            bundle.update(draft=draft.model_dump(mode="json"), binding=pins)
            report = next(
                (
                    r
                    for r in reversed(s.outer.critiques)
                    if r.block_id == block
                    and r.version == draft.version
                    and r.snapshot_id == bundle["snapshot_id"]
                    and r.context_hash == basis
                ),
                None,
            )
            if not report:
                answer = proposal(ctrl, "critic", key, bundle, review=True)
                if (
                    not isinstance(answer, Critique)
                    or answer.model_dump(include=set(pins)) != pins
                ):
                    raise StateError(
                        "stale_critique",
                        block,
                        "Critic reviewed a different artifact",
                        "Check the pinned review context.",
                        3,
                    )
                report = CriticRecord(
                    **answer.model_dump(),
                    snapshot_id=bundle["snapshot_id"],
                    context_hash=basis,
                    dispatch_id=ctrl.view().research.workflow.handoffs[key],
                )
                Responses(p).critique(report, intent.actor, intent.reason)
            if report.verdict == "accept" or turn == rounds:
                final = audit(p, actor=intent.actor, reason=intent.reason, reuse=True)
                return {
                    "block": block,
                    "rounds": turn,
                    "verdict": report.verdict,
                    "passed": final.passed,
                    "audit": final.model_dump(mode="json"),
                }
            bundle["critique"] = report.model_dump(mode="json")
            revision = proposal(ctrl, "author", key + ":revise", bundle, review=True)
            if not isinstance(revision, DraftInput) or revision.block_id != block:
                raise StateError(
                    "invalid_revision",
                    block,
                    "Author changed the target block",
                    "Review the revision manually.",
                    3,
                )
            Responses(p).register(revision, draft.version, intent.actor, intent.reason)
