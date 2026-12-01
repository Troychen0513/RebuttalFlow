"""Reviewable local copies; no tickets, credentials or publisher integration."""

import re
from hashlib import sha256
from pathlib import Path
from typing import Any
from urllib.parse import quote

from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.responses import Responses
from rebuttalflow.controller.reviews import invalid
from rebuttalflow.outer_loop.linters import check

TRACKING = re.compile(r"<!--\s*(?:rf:|rebuttalflow:).*?-->", re.IGNORECASE | re.DOTALL)


def export_replies(
    p: Project,
    output: Path | None = None,
    *,
    allow_stale: bool = False,
    dry_run: bool = False,
    inspector: bool = False,
) -> dict[str, Any]:
    with p.session(dry_run=dry_run) as s:
        from rebuttalflow.controller.next_actions import compute_next_actions

        summary = compute_next_actions(s)
        if inspector:
            output = (
                p.workspace.project_dir
                / "rebuttal-exports"
                / f"revision-{s.event_count}"
            )
        target = (output or (p.workspace.project_dir / "rebuttal-export")).absolute()
        if target.resolve() != target or target.is_relative_to(p.workspace.root):
            raise invalid(
                "output", "Export outside .rebuttal to a non-symlink directory"
            )
        bundle = Responses(p).inputs(s)
        report = check(bundle)
        stale_rules = set(summary["stale_reasons"])
        failures = [
            f
            for f in report.findings
            if f.level == "FAIL" and not (allow_stale and f.rule in stale_rules)
        ]
        if failures or (summary["stale_count"] and not allow_stale):
            raise StateError(
                "export_blocked",
                "replies",
                ", ".join(sorted(stale_rules | {f.rule for f in failures})),
                "Run audit and stale; fix all replies before exporting.",
                4,
            )
        docs: dict[str, str] = {}
        rows = []
        replies = []
        for draft in sorted(bundle.drafts, key=lambda d: d.target_reviewer):
            if inspector:
                replies.append(
                    {
                        "reviewer": draft.target_reviewer,
                        "version": draft.version,
                        "text": draft.text,
                        "registered_sha256": sha256(draft.text.encode()).hexdigest(),
                        "pdf_hash": draft.pdf_hash,
                    }
                )
            name = (
                "General"
                if draft.target_reviewer == "general"
                else quote(draft.target_reviewer, safe="")
            ) + ".md"
            body = TRACKING.sub("", draft.text).strip()
            if not body or name.casefold() in {n.casefold() for n in docs}:
                raise invalid("export", "Empty reply or duplicate export filename")
            docs[name] = body
            rows.append(
                {
                    "file": name,
                    "characters": len(body),
                    "words": len(body.split()),
                    "character_limit": bundle.venue.character_limit,
                }
            )
    # Never overwrite research files, silently mix old reviewers, or follow symlinks.
    if target.exists() and (
        not target.is_dir() or {x.name for x in target.iterdir()} - docs.keys()
    ):
        raise invalid("output", "Choose an empty export directory")
    for name, body in docs.items():
        path = target / name
        if path.is_symlink() or (
            path.exists() and (not path.is_file() or path.read_text() != body)
        ):
            raise invalid("output", "Choose a new directory for a changed export")
    if not dry_run:
        target.mkdir(parents=True, exist_ok=True)
        for name, body in docs.items():
            if not (target / name).exists():
                with (target / name).open("x", encoding="utf-8") as f:
                    f.write(body)
    result = {
        "output": str(target),
        "files": rows,
        "stale_preview": bool(summary["stale_count"]),
        "dry_run": dry_run,
    }
    return (
        {"mode": "local_only", "replies": replies, "export": result}
        if inspector
        else result
    )
