"""Content-bound, one-note approvals. All methods taking a projection run under its lock."""

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from pydantic import ValidationError

from rebuttalflow.controller.artifacts import read_raw, workspace_file
from rebuttalflow.controller.author_routes import (
    REPLY_FIELDS,
    active,
    is_public_comment,
    literal_groups,
)
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.responses import AuditInput, Responses, review_basis
from rebuttalflow.controller.reviews import invitation_text_limit
from rebuttalflow.models.approval import Note, NoteEdit, Ticket
from rebuttalflow.models.audit import AuditReport
from rebuttalflow.models.rehearsal import DEMO_ACTOR, DEMO_FORUM
from rebuttalflow.state.snapshot import Projection


def gate(reason: str) -> StateError:
    return StateError(
        "approval_blocked",
        "approval",
        reason,
        "Inspect the audit, exact artifacts and target before issuing a new human approval. Never retry an ambiguous write.",
        5,
    )


class Approvals:
    def __init__(self, project: Project, checker: Callable[[AuditInput], AuditReport]):
        self.project = project
        self.checker = checker

    def _binding(
        self, s: Projection, block: str
    ) -> tuple[str, str, str | None, NoteEdit]:
        d = s.outer.drafts.get(block)
        if not d:
            raise gate("Unknown response block")
        bundle = Responses(self.project).inputs(s)
        bundle.require_claim_checks = True
        # Standalone Phase 1 audits accept file-based citations; publication does not.
        bundle.evidence = {
            k: v for k, v in bundle.evidence.items() if k in s.research.evidence
        }
        text = bundle.files[block]
        if text is None or text != d.text:
            raise gate("Draft bytes differ from the registered response")
        sha = "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()
        pdf = bundle.build.pdf_sha256 if bundle.build else None
        if (bundle.build and not bundle.pdf_intact) or d.pdf_hash != pdf:
            raise gate("PDF bytes or bound PDF version changed")
        if not pdf and d.paper_edit_locations:
            raise gate("A response reporting paper changes requires the compiled PDF")
        cfg = self.project.validate_config()
        venue, remote = cfg.venue, cfg.openreview
        route = remote.targets.get(d.target_reviewer)
        entry = bundle.archive
        if (
            not route
            or remote.forum_id != entry.forum_id
            or str(remote.api_base).rstrip("/") != "https://api2.openreview.net"
        ):
            raise gate(
                "Forum, API origin or reviewer target is not configured for publication"
            )
        archive = read_raw(self.project.workspace, entry)
        invitations = [
            v for v in archive.invitations if v.get("id") == route.invitation
        ]
        if len(invitations) != 1:
            raise gate(
                "Configured invitation not present in the current forum snapshot"
            )
        private = s.research.workflow.author_forum is not None
        if (private or entry.forum_id == DEMO_FORUM) and is_public_comment(
            route.invitation
        ):
            raise gate(
                "Public Comment cannot substitute for an author rebuttal invitation"
            )
        if private and (
            s.research.workflow.author_snapshot != entry.snapshot_id
            or s.research.workflow.author_forum != entry.forum_id
        ):
            raise gate("The author-approved review snapshot has changed")
        fields = invitations[0]
        for key in ("edit", "note", "content"):
            child = fields.get(key)
            fields = child if isinstance(child, dict) else {}
        if not isinstance(fields, dict) or route.content_field not in fields:
            raise gate(
                "Configured text field is not declared by the current invitation"
            )
        limit = invitation_text_limit(fields[route.content_field])
        if limit is not None and len(text) > limit:
            raise gate("Response exceeds the current invitation's character limit")
        replyto = entry.forum_id
        if d.target_reviewer != "general":
            notes = {s.get_issue(k).source_note_id for k in d.issue_ids}
            if (
                len(notes) != 1
                or entry.reviewers.get(next(iter(notes))) != d.target_reviewer
            ):
                raise gate(
                    "Reviewer does not identify a single current official review"
                )
            replyto = notes.pop()
        if private:
            inv = invitations[0]
            if not active(inv):
                raise gate(
                    "Response invitation is not active in the archived venue rules"
                )
            if route.content_field.casefold() not in REPLY_FIELDS:
                raise gate(
                    "Select an author response field, not an Official Review field"
                )
            for field, expected in (("replyto", replyto), ("forum", entry.forum_id)):
                constraint = inv["edit"]["note"].get(field)
                literal = (
                    constraint.get("const")
                    if isinstance(constraint, dict)
                    else constraint
                )
                if literal is not None and literal != expected:
                    raise gate("Response invitation targets a different " + field)
            edit = inv["edit"]
            for field, spec, chosen in (
                ("signatures", edit, route.signatures),
                ("signatures", edit["note"], route.signatures),
                ("readers", edit["note"], route.readers),
                ("writers", edit["note"], route.writers),
            ):
                fixed = literal_groups(spec.get(field))
                if fixed and set(fixed) != set(chosen):
                    raise gate(
                        "Configured " + field + " differ from the archived invitation"
                    )
        if (
            not venue.verified_by_human
            or venue.character_limit is None
            or len(text) > venue.character_limit
        ):
            raise gate(
                "An explicit human-verified venue character limit is required and must be met"
            )
        if (
            not s.outer.audit
            or not s.outer.audit.passed
            or not d.audit_passed
            or not self.checker(bundle).passed
        ):
            raise gate("Latest stored and fresh deterministic audits must both pass")
        if not any(
            r.block_id == block
            and r.version == d.version
            and r.content_hash == sha
            and r.pdf_hash == pdf
            and r.snapshot_id == entry.snapshot_id
            and r.context_hash == review_basis(s, block)
            and (not private or r.verdict == "accept")
            for r in s.outer.audit.critic_reviews
        ):
            raise gate("Run draft review for the current response and review snapshot")
        edit = NoteEdit(
            invitation=route.invitation,
            signatures=route.signatures,
            note=Note(
                forum=entry.forum_id,
                replyto=replyto,
                readers=route.readers,
                writers=route.writers,
                signatures=route.signatures,
                content={route.content_field: {"value": text}},
            ),
        )
        return route.note_type, sha, pdf, edit

    def create(
        self,
        block: str,
        actor: str,
        reason: str,
        minutes: int,
        *,
        dry_run: bool = False,
        reviewed: Ticket | None = None,
    ) -> Ticket:
        if (
            not actor.startswith("human:")
            or not actor[6:].strip()
            or not reason.strip()
            or not 1 <= minutes <= 1440
        ):
            raise gate(
                "Supply a named human, nonblank reason and a lifetime of 1 to 1440 minutes"
            )
        with self.project.session(dry_run=dry_run) as s:
            for prior in s.approvals.items.values():
                if (
                    prior.response_block_ids == [block]
                    and prior.status != "invalidated"
                ):
                    if (
                        prior.status == "ready"
                        and datetime.now(UTC) >= prior.expires_at
                        and not dry_run
                    ):
                        self.update(s, prior, "Expired approval", status="invalidated")
                        raise gate(
                            "Expired approval invalidated; re-audit before approving"
                        )
                    raise gate(f"Block already has a {prior.status} approval")
            kind, sha, pdf, edit = self._binding(s, block)
            d = s.outer.drafts[block]
            if any(s.get_issue(k).status != "audited" for k in d.issue_ids):
                raise gate("All mapped issues must be audited")
            now = datetime.now(UTC)
            ticket = Ticket(
                dry_run_only=s.research.workflow.author_forum is not None
                or edit.note.forum == DEMO_FORUM,
                approval_id="approval_" + uuid4().hex,
                target_forum=edit.note.forum,
                target_note_type=kind,
                target_reviewer=d.target_reviewer,
                response_block_ids=[block],
                content_hash=sha,
                pdf_hash=pdf,
                approved_by=actor,
                approved_at=now,
                expires_at=now + timedelta(minutes=minutes),
                draft_version=d.version,
                payload=edit,
            )
            if reviewed and (
                ticket.payload,
                ticket.content_hash,
                ticket.pdf_hash,
                ticket.draft_version,
                ticket.target_note_type,
            ) != (
                reviewed.payload,
                reviewed.content_hash,
                reviewed.pdf_hash,
                reviewed.draft_version,
                reviewed.target_note_type,
            ):
                raise gate("Target or response changed after the human preview")
            if not dry_run:
                self.project.approval(s, ticket, actor, reason)
            return ticket

    def update(
        self, s: Projection, old: Ticket, reason: str, **fields: object
    ) -> Ticket:
        ticket = Ticket.model_validate({**old.model_dump(), **fields})
        self.project.approval(s, ticket, "publisher", reason)
        return ticket

    def retire_expired_previews(self) -> None:
        """Allow a paused private workflow to ask for fresh approval, never a live renewal."""
        with self.project.session(write=True) as state:
            for ticket in list(state.approvals.items.values()):
                if (
                    ticket.dry_run_only
                    and ticket.status == "ready"
                    and datetime.now(UTC) >= ticket.expires_at
                ):
                    self.update(
                        state, ticket, "Expired dry-run approval", status="invalidated"
                    )

    def verify(self, s: Projection, aid: str, *, dry_run: bool) -> Ticket:
        t = s.approvals.items.get(aid)
        if not t or t.status != "ready" or t.used:
            raise gate(
                f"Approval is {t.status if t else 'unknown'}; not available for submission"
            )
        if not dry_run and (
            t.dry_run_only or s.research.workflow.author_forum is not None
        ):
            raise gate("Private review workflow approvals are dry-run only")
        if not dry_run and (
            t.approved_by == DEMO_ACTOR or t.target_forum == DEMO_FORUM
        ):
            raise gate("Synthetic Codex rehearsal approvals are dry-run only")
        try:
            if not t.approved_at <= datetime.now(UTC) < t.expires_at:
                raise gate("Approval expired or not yet valid")
            path = workspace_file(self.project.workspace, f"approvals/{aid}.json")
            if Ticket.model_validate_json(path.read_bytes()) != t:
                raise gate("Approval file differs from the committed event")
            [block] = t.response_block_ids
            binding = self._binding(s, block)
            d = s.outer.drafts[block]
            if (
                (t.target_note_type, t.content_hash, t.pdf_hash, t.payload) != binding
                or d.approval_id != aid
                or t.target_reviewer != d.target_reviewer
                or t.draft_version != d.version
                or any(s.get_issue(k).status != "approved" for k in d.issue_ids)
            ):
                raise gate("Approved target, content, PDF or issue state changed")
        except (OSError, ValidationError, StateError) as exc:
            if not dry_run:
                self.update(
                    s, t, "Approval preflight no longer matches", status="invalidated"
                )
            if isinstance(exc, StateError):
                raise
            raise gate("Required artifact is missing or invalid") from exc
        return t
