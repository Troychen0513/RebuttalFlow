from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from rebuttalflow.controller.approval_ctrl import Approvals, gate
from rebuttalflow.models.approval import Ticket

Payload = dict[str, Any]


def submit(
    ctrl: Approvals,
    aid: str,
    post: Callable[[Payload], Payload] | None = None,
    *,
    confirmed: Ticket | None = None,
) -> Payload:
    """A missing transport means read-only. Reserve durably before the sole POST."""
    dry = post is None
    with ctrl.project.session(dry_run=dry) as s:
        ticket = ctrl.verify(s, aid, dry_run=dry)
        if confirmed is not None and confirmed != ticket:
            raise gate("Approval changed after interactive confirmation")
        payload = ticket.payload.model_dump(mode="json")
        result = {
            "approval": aid,
            "content_hash": ticket.content_hash,
            "pdf_hash": ticket.pdf_hash,
            "target_note_type": ticket.target_note_type,
            "payload": payload,
        }
        if post is None:
            return {**result, "dry_run": True}
        now = datetime.now(UTC)
        if now >= ticket.expires_at:
            raise gate("Approval expired before reservation")
        reserved = ctrl.update(
            s,
            ticket,
            "Reserve single publication attempt",
            status="reserved",
            reserved_at=now,
        )
        try:
            response = post(payload)
            note = response["note"]
            note_id = note["id"]
            if (
                not isinstance(note_id, str)
                or not note_id.strip()
                or note_id in s.outer.reviews[-1].note_hashes
                or note_id == ticket.target_forum
                or any(
                    t.published_note_id == note_id for t in s.approvals.items.values()
                )
                or note.get("forum", ticket.target_forum) != ticket.target_forum
                or note.get("replyto", ticket.payload.note.replyto)
                != ticket.payload.note.replyto
            ):
                raise ValueError("ambiguous receipt")
        except Exception:  # noqa: BLE001 - every transport error after reservation is ambiguous.
            ctrl.update(
                s,
                reserved,
                "Unknown remote outcome; reconcile manually",
                status="uncertain",
            )
            raise gate(
                "No unambiguous new note receipt. Check OpenReview manually"
            ) from None
        final = ctrl.update(
            s,
            reserved,
            "Recorded successful note receipt",
            status="submitted",
            used=True,
            used_at=now,
            submitted_at=datetime.now(UTC),
            published_note_id=note_id,
        )
        return {**result, "note_id": note_id, "submitted_at": final.submitted_at}
