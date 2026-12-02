from datetime import date
from typing import Any

from rebuttalflow.controller.project import Changes, Project, Projection
from rebuttalflow.models.recon import ReferenceRecon
from rebuttalflow.outer_loop.recon.extractor import candidates
from rebuttalflow.outer_loop.recon.fetcher import (
    Transport,
    contemporaneous,
    http,
    probe,
)


def note_difference(p: Project, ref_id: str, text: str) -> ReferenceRecon:
    comparison = text.strip()
    if not comparison:
        raise ValueError("Write a comparison for the cited work")

    def update(state: Projection) -> Changes:
        ref = state.refs.get(ref_id)
        if ref is None:
            raise ValueError(f"Unknown reference: {ref_id}")
        if ref.differentiation_note == comparison:
            return Changes()
        updated = ref.model_copy(update={"differentiation_note": comparison})
        return Changes(refs={ref_id: updated})

    return p.transact("note_reference_difference", update).refs[ref_id]


def recon(
    p: Project,
    titles: list[str] | None,
    links: dict[str, list[str]],
    online: bool,
    submitted: date | None = None,
    transport: Transport | None = None,
) -> list[ReferenceRecon]:
    state = p.read()
    owners = {r.reviewer_id for r in state.review.reviewers} if state.review else set()
    if any(set(ids) - state.issues.keys() - owners for ids in links.values()):
        raise ValueError("Unknown issue or reviewer link")
    requested = [(title, links.get(title, [])) for title in titles or []]
    if titles is None:
        for r in state.review.reviewers if state.review else ():
            requested.extend(
                (title, [r.reviewer_id]) for title in candidates(r.raw_text)
            )
        for note in state.followups.values():
            requested.extend((t, [note.reviewer_id]) for t in candidates(note.raw_text))
        requested.extend(
            (ref.query_title, ref.mentioned_by) for ref in state.refs.values()
        )
    targets: dict[str, tuple[str, set[str]]] = {}
    for title, mentioned_by in requested:
        key = _title_key(title)
        if not key or len(title) > 300:
            raise ValueError("Invalid reference title")
        targets.setdefault(key, (title.strip(), set()))[1].update(mentioned_by)
    cached = {_title_key(r.query_title): r for r in state.refs.values()}
    date_used = submitted or p.config().submission_date
    fetched: dict[str, dict[str, Any]] = {}
    for key, (title, _) in targets.items():
        old = cached.get(key)
        if online and (not old or old.fetch_status != "fetched"):
            fetched[key] = probe(title, date_used, transport or http)
    ids: list[str] = []

    def merge(s: Projection) -> Changes:
        delta = Changes()
        index = {_title_key(r.query_title): r for r in s.refs.values()}
        n = max(
            [int(k[4:]) for k in s.refs if k.startswith("REF-") and k[4:].isdigit()]
            or [0]
        )
        for name, (title, owners) in targets.items():
            old = index.get(name)
            if not old:
                n += 1
                old = ReferenceRecon(ref_id=f"REF-{n:02}", query_title=title)
            data = fetched.get(name, {}) if old.fetch_status != "fetched" else {}
            ref = ReferenceRecon.model_validate(
                {
                    **old.model_dump(),
                    **data,
                    "mentioned_by": sorted(set(old.mentioned_by) | owners),
                }
            )
            if date_used and ref.first_public_date:
                ref.is_contemporaneous = contemporaneous(
                    ref.first_public_date, date_used
                )
            ids.append(ref.ref_id)
            if ref != s.refs.get(ref.ref_id):
                delta.refs[ref.ref_id] = ref
            for key in owners & s.issues.keys():
                i = delta.issues.get(key) or s.issues[key]
                if ref.ref_id not in i.ref_ids:
                    delta.issues[key] = i.model_copy(
                        update={"ref_ids": [*i.ref_ids, ref.ref_id]}
                    )
        return delta

    result = p.transact("recon_references", merge)
    return [result.refs[k] for k in ids]


def _title_key(title: str) -> str:
    return " ".join(title.casefold().split())
