"""Derived human-readable files; the event log owns response text and mappings."""

import hashlib
import json
from pathlib import Path
from urllib.parse import quote

import yaml

from rebuttalflow.models.config import VenueConfig
from rebuttalflow.models.review import ArchiveEntry, ReviewData
from rebuttalflow.state.atomic_io import atomic_write
from rebuttalflow.state.errors import StateError
from rebuttalflow.state.outer import Change, OuterState
from rebuttalflow.state.workspace import Workspace


def digest(value: object) -> str:
    try:
        canonical = json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode()
    except (ValueError, TypeError) as exc:
        raise StateError(
            "invalid_json",
            "review",
            "Snapshot contains a non-JSON value",
            "Supply finite numbers and valid UTF-8 JSON.",
            2,
        ) from exc
    return hashlib.sha256(canonical).hexdigest()


def workspace_file(ws: Workspace, relative: str) -> Path:
    target = ws.root / relative
    if target.resolve() != target or not target.is_relative_to(ws.root):
        raise StateError(
            "unsafe_path",
            relative,
            "Workspace path escapes its location or contains a symlink",
            "Use ordinary workspace directories.",
            2,
        )
    return target


def draft_name(target: str) -> str:
    return (
        "drafts/general_response.md"
        if target == "general"
        else f"drafts/reviewer_{quote(target, safe='')}.md"
    )


def read_raw(ws: Workspace, entry: ArchiveEntry) -> ReviewData:
    manifest = workspace_file(ws, f"raw_reviews/{entry.snapshot_id}/manifest.json")
    if ArchiveEntry.model_validate_json(manifest.read_bytes()) != entry:
        raise StateError(
            "archive_changed",
            entry.snapshot_id,
            "Immutable manifest differs from the audit log",
            "Restore the original snapshot manifest.",
        )
    data = ReviewData.model_validate_json(
        workspace_file(ws, f"raw_reviews/{entry.snapshot_id}/raw.json").read_bytes()
    )
    if digest(data.model_dump()) != entry.raw_hash:
        raise StateError(
            "archive_changed",
            entry.snapshot_id,
            "Immutable snapshot checksum mismatch",
            "Restore the original raw archive from backup.",
        )
    return data


def _venue_hint(ws: Workspace, entry: ArchiveEntry, *, rebuilding: bool) -> None:
    try:
        cfg = ws.config()
    except (StateError, FileNotFoundError):
        if not rebuilding:
            raise
        # A missing or invalid human-owned config cannot be reconstructed from events.
        return
    hint = VenueConfig(character_limit=entry.suggested_limit, verified_by_human=False)
    if cfg.venue_suggestion != hint:
        cfg.venue_suggestion = hint
        atomic_write(
            ws.root / "config.yaml",
            yaml.safe_dump(cfg.model_dump(mode="json"), sort_keys=False),
        )


def materialize(ws: Workspace, state: OuterState, change: Change | None = None) -> None:
    if state.reviews and (change is None or change.review):
        atomic_write(
            workspace_file(ws, "raw_reviews/manifest.json"),
            json.dumps([r.model_dump(mode="json") for r in state.reviews], indent=2)
            + "\n",
        )
        _venue_hint(ws, state.reviews[-1], rebuilding=change is None)
    drafts = (
        state.drafts.values()
        if change is None
        else ([change.draft] if change.draft else [])
    )
    for draft in drafts:
        if draft.draft_path != draft_name(draft.target_reviewer):
            raise StateError(
                "invalid_draft_path",
                "draft_path",
                "Noncanonical draft location",
                "Inspect the event log manually.",
            )
        atomic_write(workspace_file(ws, draft.draft_path), draft.text)
    for review in (
        state.critiques
        if change is None
        else ([change.critique] if change.critique else [])
    ):
        atomic_write(
            workspace_file(ws, f"audits/{review.dispatch_id}.json"),
            review.model_dump_json(indent=2) + "\n",
        )
    report = state.audit
    for suffix in ("json", "md"):
        path = workspace_file(ws, "audits/audit_report." + suffix)
        if report is None:
            path.unlink(missing_ok=True)
        elif suffix == "json":
            atomic_write(
                path,
                json.dumps({"passed": report.passed, **report.model_dump()}, indent=2)
                + "\n",
            )
        else:
            lines = [
                f"- **{f.level}** {f.rule} ({f.target}): {f.message}"
                for f in report.findings
            ]
            if report.critic_reviews:
                lines += [
                    "",
                    "## Author / Critic history (advisory)",
                    *(
                        f"- {r.block_id} v{r.version}: {r.verdict}. {r.feedback} ({r.dispatch_id})"
                        for r in report.critic_reviews
                    ),
                ]
            atomic_write(
                path,
                "# Rebuttal audit: "
                + ("PASS" if report.passed else "FAIL")
                + "\n\n"
                + "\n".join(lines)
                + "\n",
            )
    if change is None:
        # Remove only temporary files belonging to known materialized artifacts.
        names = [
            "raw_reviews/manifest.json",
            "audits/audit_report.md",
            "audits/audit_report.json",
            *(d.draft_path for d in state.drafts.values()),
        ]
        for name in names:
            target = workspace_file(ws, name)
            for temp in target.parent.glob(target.name + ".*.tmp"):
                temp.unlink()
