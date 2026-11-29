from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from rebuttalflow.controller.approval_ctrl import Approvals, gate
from rebuttalflow.models.approval import Ticket

Payload = dict[str, Any]


def _receipt_matches(response: Payload, ticket: Ticket) -> bool:
    """An id-only receipt is valid; any echoed binding must agree with the sealed edit."""
    expected = ticket.payload
    note = response["note"]
    if (
        response.get("invitation", expected.invitation) != expected.invitation
        or note.get("forum", expected.note.forum) != expected.note.forum
        or note.get("replyto", expected.note.replyto) != expected.note.replyto
    ):
        return False
    for obj, key, groups in (
        (response, "signatures", expected.signatures),
        (note, "signatures", expected.note.signatures),
        (note, "readers", expected.note.readers),
        (note, "writers", expected.note.writers),
    ):
        if key in obj and (
            not isinstance(obj[key], list) or sorted(obj[key]) != sorted(groups)
        ):
            return False
    if "content" in note:
        fields = note["content"]
        if (
            not isinstance(fields, dict)
            or fields.keys() != expected.note.content.keys()
        ):
            return False
        return all(
            isinstance(fields[k], dict) and fields[k].get("value") == field["value"]
            for k, field in expected.note.content.items()
        )
    return True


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
                or not _receipt_matches(response, ticket)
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
