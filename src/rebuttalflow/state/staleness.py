"""Compare explicit bindings and semantic event order; never infer a verdict from a metric."""

from rebuttalflow.models.adaptation import StaleItem, StalenessReport, StaleReason
from rebuttalflow.state.impact import bindings, impact_from_bindings
from rebuttalflow.state.projection import Projection


def evaluate_staleness(projection: Projection) -> StalenessReport:
    s = projection
    rows: set[tuple[str, str, StaleReason, str]] = set()
    decisions_due: dict[str, list[str]] = {}

    def add(kind: str, key: str, why: StaleReason, source: str) -> None:
        rows.add((kind, key, why, source))

    drafts = s.outer.drafts
    graph = bindings(s)
    impacts = {
        eid: impact_from_bindings(s, graph, "evidence", eid)
        for eid in s.research.evidence
    }
    for i in s.issues.items.values():
        if not s.outer.reviews:
            continue
        note = i.source_note_id
        clock = s.seq("note", note)
        mismatch = bool(
            i.source_hash and i.source_hash != s.outer.reviews[-1].note_hashes.get(note)
        )
        if (
            mismatch
            or clock
            and (not i.human_confirmed or s.seq("issue", i.id) < clock)
        ):
            add("issue", i.id, "review_updated", note)
        for st in s.strategies.items.values():
            if i.id in st.issue_ids and (
                mismatch or s.seq("strategy", st.strategy_id) < clock
            ):
                add("strategy", st.strategy_id, "review_updated", note)
        for d in drafts.values():
            if i.id in d.issue_ids and (
                mismatch or s.seq("response_block", d.block_id) < clock
            ):
                add("response_block", d.block_id, "review_updated", note)

    for eid, e in s.research.evidence.items():
        task = s.tasks.items.get(e.task_id or "")
        obsolete = bool(
            task
            and (
                e.protocol_hash != task.protocol_hash
                or any(
                    s.runs.items[r].protocol_version != task.protocol_version
                    for r in e.source_run_ids
                    if r in s.runs.items
                )
            )
        )
        if obsolete:
            add("evidence", eid, "protocol_superseded", task.task_id if task else eid)
        impact = impacts[eid]
        adverse = bool(
            e.external_source
            and any(v != "supports" for v in e.external_source.claim_impacts.values())
            or s.strategies.items
            and (
                e.validation_status == "rejected"
                or any(
                    eid in c.contradicting_evidence_ids
                    for c in s.research.claims.values()
                )
            )
        )
        clock = s.seq("evidence", eid)
        stale_blocks = set[str]()
        affected = {
            x.entity_id
            for x in impact.impacted_items
            if x.entity_type == "response_block"
        }
        for item in impact.impacted_items:
            typ, k = item.entity_type, item.entity_id
            if obsolete and typ in {"claim", "response_block"}:
                claim_ids = {
                    c.claim_id
                    for c in s.research.claims.values()
                    if eid in c.supporting_evidence_ids + c.contradicting_evidence_ids
                }
                if (typ == "claim" and k in claim_ids) or (
                    typ == "response_block"
                    and (
                        eid in drafts[k].evidence_ids
                        or claim_ids.intersection(drafts[k].claim_ids)
                    )
                ):
                    add(typ, k, "protocol_superseded", eid)
            if typ not in {
                "issue",
                "strategy",
                "claim",
                "response_block",
                "manuscript_change",
                "audit",
            }:
                continue
            if typ == "strategy" and s.strategies.items[k].status in {
                "rejected",
                "superseded",
            }:
                continue
            if typ in {"issue", "strategy"} and not adverse:
                # A routine result can require revising the prose without reopening Gate 1 or 2.
                continue
            confirmed = [
                r
                for r in s.reevaluations.items.values()
                if r.status == "confirmed"
                and eid in r.trigger_evidence_ids
                and (
                    typ == "strategy"
                    and r.strategy_id == k
                    or typ == "issue"
                    and k in s.strategies.items[r.strategy_id].issue_ids
                    or typ == "claim"
                    and k in r.claim_impacts
                )
            ]
            refreshed = max(
                [
                    s.seq(typ, k),
                    *(s.seq("reevaluation", r.reevaluation_id) for r in confirmed),
                ]
            )
            if refreshed < clock:
                add(typ, k, "evidence_changed", eid)
                if typ == "response_block":
                    stale_blocks.add(k)
        if len(impact.affected_reviewers) > 1 and affected - stale_blocks:
            for block in stale_blocks:
                add("response_block", block, "cross_reviewer_drift", eid)
        # Only explicit adverse judgments open Gate 2. A supporting result alone does not.
        has_plan = False
        for item in impact.impacted_items:
            if item.entity_type != "strategy":
                continue
            st = s.strategies.items[item.entity_id]
            if st.status not in {
                "confirmed",
                "in_progress",
                "completed",
                "needs_revision",
            }:
                continue
            decisions = [
                r
                for r in s.reevaluations.items.values()
                if st.strategy_id in {r.strategy_id, r.proposed_strategy_id}
                and eid in r.trigger_evidence_ids
            ]
            has_plan = True
            pending = any(
                r.status == "proposed"
                and (
                    r.verdict != "still_valid"
                    or any(v != "supports" for v in r.claim_impacts.values())
                )
                for r in decisions
            )
            last = max(
                (r for r in decisions if r.status == "confirmed"),
                key=lambda r: s.seq("reevaluation", r.reevaluation_id),
                default=None,
            )
            blocked = bool(last and last.verdict == "blocked_needs_human")
            resolved = bool(
                last
                and not blocked
                and s.seq("reevaluation", last.reevaluation_id) >= clock
            )
            if pending or (adverse or blocked) and not resolved:
                decisions_due.setdefault(eid, []).append(st.strategy_id)
                for block in affected:
                    add("response_block", block, "evidence_changed", eid)
        if adverse and not has_plan:
            decisions_due[eid] = []
            for block in affected:
                add("response_block", block, "evidence_changed", eid)

    pdf_by_build = {b.build_id: b.pdf_sha256 for b in s.research.builds}
    for m in s.manuscript_changes.items.values():
        for sid in m.strategy_ids:
            if (
                s.strategies.items[sid].status == "superseded"
                and m.status != "reverted"
            ):
                add("manuscript_change", m.change_id, "strategy_superseded", sid)
        for d in drafts.values():
            if (
                m.change_id in d.manuscript_change_ids
                or set(d.issue_ids).intersection(m.issue_ids)
                or set(d.claim_ids).intersection(m.claim_ids)
            ) and s.seq("manuscript_change", m.change_id) > s.seq(
                "response_block", d.block_id
            ):
                add("response_block", d.block_id, "manuscript_changed", m.change_id)
            if m.change_id in d.manuscript_change_ids and (
                m.status in {"stale", "reverted"}
                or (
                    m.build_id
                    and s.research.builds
                    and pdf_by_build[m.build_id] != s.research.builds[-1].pdf_sha256
                )
                or any(
                    s.strategies.items[k].status == "superseded" for k in m.strategy_ids
                )
            ):
                add("response_block", d.block_id, "manuscript_changed", m.change_id)
    for d in drafts.values():
        for sid in d.strategy_ids:
            if s.strategies.items[sid].status == "superseded":
                add("response_block", d.block_id, "strategy_superseded", sid)
        if (
            s.research.builds
            and d.pdf_hash
            and d.pdf_hash != s.research.builds[-1].pdf_sha256
        ):
            add(
                "response_block",
                d.block_id,
                "manuscript_changed",
                s.research.builds[-1].build_id,
            )
    for r in s.reevaluations.items.values():
        if r.status != "confirmed":
            continue
        for eid in r.trigger_evidence_ids:
            for item in impacts[eid].impacted_items:
                if item.entity_type in {
                    "response_block",
                    "manuscript_change",
                    "audit",
                } and s.seq(item.entity_type, item.entity_id) < s.seq(
                    "reevaluation", r.reevaluation_id
                ):
                    add(item.entity_type, item.entity_id, "evidence_changed", eid)
    for k, t in s.approvals.items.items():
        if any(drafts[b].version != t.draft_version for b in t.response_block_ids):
            add("approval", k, "draft_modified", t.response_block_ids[0])
        if (
            t.pdf_hash
            and s.research.builds
            and t.pdf_hash != s.research.builds[-1].pdf_sha256
        ):
            add("approval", k, "manuscript_changed", s.research.builds[-1].build_id)
    for category, mid, why, source in list(rows):
        if category == "manuscript_change":
            for draft in drafts.values():
                if mid in draft.manuscript_change_ids:
                    add("response_block", draft.block_id, why, source)
    for critique in s.outer.critiques:
        if drafts[critique.block_id].version != critique.version:
            add("critic", critique.dispatch_id, "draft_modified", critique.block_id)
    # A late draft may still bind the superseded strategy even if its text
    # was registered after the evidence. Compare reviewers after the pivot too.
    for r in s.reevaluations.items.values():
        if r.status != "confirmed" or not r.proposed_strategy_id:
            continue
        for eid in r.trigger_evidence_ids:
            report = impacts[eid]
            blocks = {
                x.entity_id
                for x in report.impacted_items
                if x.entity_type == "response_block"
            }
            behind = {
                k
                for k in blocks
                if r.strategy_id in drafts[k].strategy_ids
                or s.seq("response_block", k) < s.seq("reevaluation", r.reevaluation_id)
            }
            if len(report.affected_reviewers) > 1 and blocks - behind:
                for k in behind:
                    add("response_block", k, "cross_reviewer_drift", eid)
    for category, k, why, source in list(rows):
        if category == "response_block":
            if k in s.audit_blocks:
                add("audit", "workspace", why, source)
            for t in s.approvals.items.values():
                if k in t.response_block_ids:
                    add("approval", t.approval_id, why, source)
    return StalenessReport(
        pending_decisions={k: sorted(v) for k, v in sorted(decisions_due.items())},
        items=[
            StaleItem(entity_type=t, entity_id=k, reason=r, source_id=i)
            for t, k, r, i in sorted(rows)
        ],
    )
