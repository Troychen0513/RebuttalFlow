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
    targets = {t: set(links.get(t, [])) for t in titles or []}
    if titles is None:
        for r in state.review.reviewers if state.review else ():
            for t in candidates(r.raw_text):
                targets.setdefault(t, set()).add(r.reviewer_id)
        for ref in state.refs.values():
            targets.setdefault(ref.query_title, set()).update(ref.mentioned_by)
    cached = {r.query_title.casefold(): r for r in state.refs.values()}
    date_used = submitted or p.config().submission_date
    fetched: dict[str, dict[str, Any]] = {}
    for t in targets:
        if not t.strip() or len(t) > 300:
            raise ValueError("Invalid reference title")
        old = cached.get(t.casefold())
        if online and (not old or old.fetch_status != "fetched"):
            fetched[t] = probe(t, date_used, transport or http)
    ids: list[str] = []

    def merge(s: Projection) -> Changes:
        delta = Changes()
        index = {r.query_title.casefold(): r for r in s.refs.values()}
        n = max(
            [int(k[4:]) for k in s.refs if k.startswith("REF-") and k[4:].isdigit()]
            or [0]
        )
        for t, owners in targets.items():
            old = index.get(t.casefold())
            if not old:
                n += 1
                old = ReferenceRecon(ref_id=f"REF-{n:02}", query_title=t)
            data = fetched.get(t, {}) if old.fetch_status != "fetched" else {}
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
            index[t.casefold()] = ref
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
