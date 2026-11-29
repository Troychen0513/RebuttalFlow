"""Use literal invitation rules only. Never expand venue templates or infer audiences."""

import re
from datetime import UTC, datetime
from typing import Any

import yaml

from rebuttalflow.controller.artifacts import read_raw, workspace_file
from rebuttalflow.controller.project import Project
from rebuttalflow.controller.reviews import invalid, invitation_text_limit, latest
from rebuttalflow.models.config import PublishTarget
from rebuttalflow.models.review import ArchiveEntry, ReviewData
from rebuttalflow.state.atomic_io import atomic_write

REPLY_FIELDS = {
    "response",
    "rebuttal",
    "comment",
    "reply",
    "author_response",
    "author_rebuttal",
}
Routes = tuple[int, dict[str, PublishTarget]]


def is_public_comment(invitation: str) -> bool:
    name = invitation.rsplit("/", 1)[-1]
    return re.sub(r"[\s_-]+", "", name).casefold() == "publiccomment"


def active(inv: dict[str, Any]) -> bool:
    now = int(datetime.now(UTC).timestamp() * 1000)
    for name in ("cdate", "duedate", "expdate", "ddate"):
        stamp = inv.get(name)
        if stamp is not None and (
            type(stamp) is not int or (stamp > now if name == "cdate" else stamp <= now)
        ):
            return False
    return True


def literal_groups(value: object) -> list[str] | None:
    if (
        isinstance(value, list)
        and value
        and all(
            isinstance(g, str) and re.fullmatch(r"[A-Za-z0-9_./~-]+", g) for g in value
        )
    ):
        return list(value)
    return None


def suggest(entry: ArchiveEntry, raw: ReviewData) -> Routes | None:
    options: dict[str, list[tuple[int, PublishTarget]]] = {
        n: [] for n in entry.reviewers
    }
    for inv in raw.invitations:
        edit = inv.get("edit")
        if (
            not active(inv)
            or is_public_comment(inv["id"])
            or not isinstance(edit, dict)
            or not isinstance(note := edit.get("note"), dict)
        ):
            continue
        replyto = note.get("replyto")
        if (
            not isinstance(replyto, str)
            or replyto not in options
            or note.get("forum") != entry.forum_id
        ):
            continue
        readers = literal_groups(note.get("readers"))
        writers = literal_groups(note.get("writers"))
        sigs = literal_groups(note.get("signatures"))
        fields = note.get("content")
        if not (
            readers
            and writers
            and sigs
            and sigs == edit.get("signatures")
            and isinstance(fields, dict)
            and len(fields) == 1
        ):
            continue
        field = next(iter(fields))
        limit = invitation_text_limit(fields[field])
        if field.casefold() not in REPLY_FIELDS or not limit or limit <= 0:
            continue
        options[replyto].append(
            (
                limit,
                PublishTarget(
                    invitation=inv["id"],
                    note_type=inv["id"].rsplit("/", 1)[-1],
                    content_field=field,
                    signatures=sigs,
                    writers=writers,
                    readers=readers,
                ),
            )
        )
    if not options or any(len(opts) != 1 for opts in options.values()):
        return None
    return min(opts[0][0] for opts in options.values()), {
        entry.reviewers[n]: opts[0][1] for n, opts in options.items()
    }


def reviewed_routes(
    project: Project, snapshot: str, *, accepted: Routes | None = None
) -> Routes | None:
    with project.session(write=accepted is not None) as s:
        entry = latest(s)
        cfg = project.validate_config()
        if (
            s.research.workflow.author_forum != entry.forum_id
            or entry.snapshot_id != snapshot
            or cfg.openreview.targets
            or cfg.venue.character_limit is not None
            or cfg.venue.verified_by_human
        ):
            if accepted is not None:
                raise invalid(
                    "config", "Venue, snapshot or routing changed during review"
                )
            return None
        routes = suggest(entry, read_raw(project.workspace, entry))
        if accepted is not None:
            if accepted != routes:
                raise invalid("invitation", "Invitations changed during human review")
            cfg.venue.character_limit, cfg.openreview.targets = accepted
            cfg.venue.verified_by_human = True
            atomic_write(
                workspace_file(project.workspace, "config.yaml"),
                yaml.safe_dump(cfg.model_dump(mode="json"), sort_keys=False),
            )
        return routes
