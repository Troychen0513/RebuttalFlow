from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from rebuttalflow.controller.artifacts import digest, read_raw, workspace_file
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.models.issue import IssueStatus, TriageProposal
from rebuttalflow.models.review import ArchiveEntry, ReviewData
from rebuttalflow.state.atomic_io import atomic_write, sync_directory
from rebuttalflow.state.errors import check_version as validate_version
from rebuttalflow.state.outer import Change, VersionedIssue
from rebuttalflow.state.snapshot import Projection


def invalid(path: str, reason: str) -> StateError:
    return StateError(
        "invalid_proposal",
        path,
        reason,
        "Correct the proposal against the latest review snapshot.",
        2,
    )


def check_version(actual: int, expected: int, entity: str) -> None:
    validate_version(actual, expected, entity)


def latest(state: Projection) -> ArchiveEntry:
    if not state.outer.reviews:
        raise StateError(
            "no_reviews",
            "raw_reviews",
            "No review snapshot registered",
            "Fetch reviews first.",
        )
    return state.outer.reviews[-1]


def text_fields(note: dict[str, Any]) -> list[str]:
    fields = []
    for value in note["content"].values():
        if isinstance(value, dict):
            value = value.get("value")
        if isinstance(value, str):
            fields.append(value)
        elif isinstance(value, list):
            fields.extend(x for x in value if isinstance(x, str))
    return fields


def note_index(data: ReviewData) -> tuple[dict[str, str], dict[str, str]]:
    hashes: dict[str, str] = {}
    reviewers: dict[str, str] = {}
    for role, notes in (("review", data.reviews), ("discussion", data.discussion)):
        for note in notes:
            key = note.get("id")
            if (
                not isinstance(key, str)
                or not key.strip()
                or not isinstance(note.get("content"), dict)
                or note.get("forum", data.forum["id"]) != data.forum["id"]
            ):
                raise invalid(
                    "notes", "Expected a note ID, content object and matching forum"
                )
            author = None
            if role == "review":
                sig = note.get("signatures")
                if (
                    not isinstance(sig, list)
                    or not sig
                    or not isinstance(sig[0], str)
                    or not sig[0].strip()
                ):
                    raise invalid(
                        "signatures", "Official review needs a reviewer signature"
                    )
                author = reviewers[key] = sig[0]
            stamp = note.get("mdate") or note.get("tcdate")
            fingerprint = digest([key, stamp, digest(note["content"]), role, author])
            if key in hashes and hashes[key] != fingerprint:
                raise invalid("notes", f"Conflicting copies of note {key}")
            hashes[key] = fingerprint
    return hashes, reviewers


def diff(
    old: ArchiveEntry | None, new: ArchiveEntry, issues: dict[str, VersionedIssue]
) -> dict[str, Any]:
    before, after = old.note_hashes if old else {}, new.note_hashes
    edited = sorted(i for i in before.keys() & after.keys() if before[i] != after[i])
    deleted = sorted(before.keys() - after.keys())
    changed = set(edited + deleted)
    discussion = ((before.keys() - old.reviewers.keys()) if old else set()) | (
        after.keys() - new.reviewers.keys()
    )
    return {
        "previous": old.snapshot_id if old else None,
        "snapshot_id": new.snapshot_id,
        "added": sorted(after.keys() - before.keys()),
        "edited": edited,
        "discussion_notifications": {
            action: sorted(keys & discussion)
            for action, keys in (
                ("added", after.keys() - before.keys()),
                ("edited", set(edited)),
                ("deleted", before.keys() - after.keys()),
            )
        },
        "deleted": deleted,
        "affected_issue_ids": sorted(
            i.id for i in issues.values() if i.source_note_id in changed
        ),
    }


def invitation_text_limit(spec: object) -> int | None:
    value = spec.get("value") if isinstance(spec, dict) else None
    param = value.get("param") if isinstance(value, dict) else None
    if not isinstance(param, dict):
        return None
    limits = [
        v for key in ("maxLength", "maxlength") if type(v := param.get(key)) is int
    ]
    return min(limits, default=None)


def suggested_limit(invitations: list[dict[str, Any]]) -> int | None:
    limits = set[int]()
    for inv in invitations:
        fields = inv
        for key in ("edit", "note", "content"):
            child = fields.get(key)
            fields = child if isinstance(child, dict) else {}
        for name, spec in fields.items():
            if name.lower() in {
                "rebuttal",
                "response",
                "comment",
                "reply",
            }:
                limit = invitation_text_limit(spec)
                if limit is not None and limit > 0:
                    limits.add(limit)
    return limits.pop() if len(limits) == 1 else None


def flag_changes(
    state: Projection, entry: ArchiveEntry, affected: list[str]
) -> list[VersionedIssue]:
    # A later discussion-only fetch need not repeat the diff that made an issue stale.
    return [
        i.model_copy(
            update={
                "status": IssueStatus.NEEDS_HUMAN_REVIEW,
                "resume_from": i.resume_from or i.status,
                "human_confirmed": False,
                "version": i.version + 1,
            }
        )
        for i in sorted(state.issues.items.values(), key=lambda item: item.id)
        if i.status not in {"rejected", "closed", "needs_human_review"}
        and (
            i.source_hash != entry.note_hashes.get(i.source_note_id)
            if i.source_hash
            else i.id in affected
        )
    ]


class Reviews:
    def __init__(self, project: Project):
        self.project = project

    def _flag_existing(
        self,
        state: Projection,
        entry: ArchiveEntry,
        result: dict[str, Any],
        actor: str,
        reason: str,
        dry_run: bool,
    ) -> None:
        changes = flag_changes(state, entry, result["affected_issue_ids"])
        if changes:
            self.project.commit_outer(
                state,
                Change(operation="flag", issues=changes),
                actor,
                reason,
                dry_run=dry_run,
            )
        result["flagged"] = [i.id for i in changes]

    def ingest(
        self,
        data: ReviewData,
        source: str,
        head: str | None,
        *,
        flag: bool = False,
        dry_run: bool = False,
        actor: str = "controller",
        reason: str = "Fetch complete forum",
    ) -> dict[str, Any]:
        if not actor.strip() or not reason.strip():
            raise invalid("actor/reason", "Fetch requires a nonempty actor and reason")
        forum = data.forum.get("id")
        if not isinstance(forum, str) or not forum.strip():
            raise invalid("forum.id", "Missing forum ID")
        hashes, reviewers = note_index(data)
        with self.project.session(write=True, dry_run=dry_run) as state:
            old = state.outer.reviews[-1] if state.outer.reviews else None
            if head != (old.snapshot_id if old else None):
                raise StateError(
                    "version_conflict",
                    "review.fetch",
                    "Another fetch committed first",
                    "Fetch again against the new head.",
                    3,
                )
            cfg = self.project.validate_config()
            if (old and old.forum_id != forum) or (
                cfg.openreview.forum_id and cfg.openreview.forum_id != forum
            ):
                raise invalid("forum.id", "Cannot mix forums in one workspace")
            ordered_invitations = sorted(
                data.invitations, key=lambda i: str(i.get("id"))
            )
            rules_hash = digest([data.forum, ordered_invitations])
            # Even identical notes need an author-view head before future polling.
            entering_author_view = source == "openreview-author-v2" and (
                not old or old.source != source
            )
            if (
                old
                and not entering_author_view
                and old.note_hashes == hashes
                and old.rules_hash == rules_hash
            ):
                read_raw(self.project.workspace, old)
                result = diff(old, old, state.issues.items)
                if flag:
                    self._flag_existing(state, old, result, actor, reason, dry_run)
                return {**result, "deduplicated": True}
            now = datetime.now(UTC)
            name = now.strftime("snapshot_%Y%m%d_%H%M%S")
            ws = self.project.workspace
            if workspace_file(ws, "raw_reviews/" + name).exists():
                name += "_" + uuid4().hex[:8]
            entry = ArchiveEntry(
                snapshot_id=name,
                fetched_at=now,
                source=source,
                forum_id=forum,
                note_hashes=hashes,
                reviewers=reviewers,
                raw_hash=digest(data.model_dump()),
                rules_hash=rules_hash,
                suggested_limit=suggested_limit(data.invitations),
            )
            result = diff(old, entry, state.issues.items)
            changes = (
                flag_changes(state, entry, result["affected_issue_ids"]) if flag else []
            )
            if flag:
                result["flagged"] = [i.id for i in changes]
            if not dry_run:
                # Only the event publishes this directory. A crash may leave an unreferenced archive, never overwrite it.
                path = workspace_file(ws, "raw_reviews/" + name)
                path.mkdir()
                atomic_write(path / "raw.json", data.model_dump_json(indent=2) + "\n")
                atomic_write(
                    path / "manifest.json", entry.model_dump_json(indent=2) + "\n"
                )
                sync_directory(path.parent)
            self.project.commit_outer(
                state,
                Change(operation="fetch", review=entry, issues=changes),
                actor,
                reason,
                dry_run=dry_run,
            )
            return {**result, "deduplicated": False}

    def difference(
        self,
        *,
        flag: bool = False,
        actor: str = "controller",
        reason: str = "Review note changed",
        dry_run: bool = False,
    ) -> dict[str, Any]:
        with self.project.session(write=flag, dry_run=dry_run) as state:
            entries = state.outer.reviews
            entry = latest(state)
            result = diff(
                entries[-2] if len(entries) > 1 else None, entry, state.issues.items
            )
            if flag:
                self._flag_existing(state, entry, result, actor, reason, dry_run)
            return result

    def raw(self, *, dry_run: bool = False) -> tuple[ArchiveEntry, ReviewData]:
        with self.project.session(dry_run=dry_run) as state:
            entry = latest(state)
            return entry, read_raw(self.project.workspace, entry)

    def triage(
        self,
        proposal: TriageProposal,
        actor: str,
        reason: str,
        *,
        dry_run: bool = False,
    ) -> list[VersionedIssue]:
        with self.project.session(write=True, dry_run=dry_run) as state:
            changes = self.triage_records(state, proposal)
            self.project.commit_outer(
                state,
                Change(operation="triage", issues=list(changes.values())),
                actor,
                reason,
                dry_run=dry_run,
            )
            return list(changes.values())

    def triage_records(
        self, state: Projection, proposal: TriageProposal
    ) -> dict[str, VersionedIssue]:
        entry = latest(state)
        if entry.snapshot_id != proposal.snapshot_id:
            raise invalid("snapshot_id", "Proposal refers to a stale snapshot")
        notes = {n["id"]: n for n in read_raw(self.project.workspace, entry).reviews}
        changes: dict[str, VersionedIssue] = {}
        for item in proposal.issues:
            old = state.issues.items.get(item.id)
            check_version(old.version if old else 0, item.expected_version, item.id)
            if item.id in changes or (
                old
                and (
                    old.source_note_id != item.source_note_id
                    or old.original_quote != item.original_quote
                    or old.status not in {"new", "triaged", "needs_human_review"}
                )
            ):
                raise invalid("issue.id", "Duplicate issue or ineligible revision")
            if entry.reviewers.get(item.source_note_id) != item.review_id:
                raise invalid(
                    "source_note_id", "Unknown source review or wrong reviewer"
                )
            quote = " ".join(item.original_quote.split())
            if not any(
                quote in " ".join(s.split())
                for s in text_fields(notes[item.source_note_id])
            ):
                raise invalid(
                    "original_quote",
                    "Original quote is not a substring of a source field",
                )
            changes[item.id] = VersionedIssue(
                **item.model_dump(exclude={"expected_version"}),
                # Triage replaces the interpretation, not its historical research links.
                task_ids=old.task_ids if old else [],
                cluster_id=old.cluster_id if old else None,
                active_strategy_id=old.active_strategy_id if old else None,
                disposition=old.disposition if old else None,
                disposition_reason=old.disposition_reason if old else None,
                evidence_ids=old.evidence_ids if old else [],
                version=item.expected_version + 1,
                status=IssueStatus.TRIAGED,
                source_hash=entry.note_hashes[item.source_note_id],
            )
        return changes

    def confirm(
        self, key: str, version: int, actor: str, reason: str, *, dry_run: bool = False
    ) -> VersionedIssue:
        with self.project.session(write=True, dry_run=dry_run) as state:
            entry = latest(state)
            old = state.get_issue(key)
            check_version(old.version, version, key)
            if (
                old.status != "triaged"
                or not old.route
                or old.human_confirmed
                or old.source_hash != entry.note_hashes.get(old.source_note_id)
            ):
                raise invalid(
                    key, "Import current, quote-verified triage before confirmation"
                )
            read_raw(self.project.workspace, entry)
            new = old.model_copy(
                update={"human_confirmed": True, "version": version + 1}
            )
            self.project.commit_outer(
                state,
                Change(operation="confirm", issues=[new]),
                actor,
                reason,
                dry_run=dry_run,
            )
            return new
