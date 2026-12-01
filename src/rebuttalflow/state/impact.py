"""Directional impact closure over explicit bindings, not the whole connected component."""

import json
import re
from collections import defaultdict, deque
from datetime import UTC, datetime
from hashlib import sha256

from pydantic import TypeAdapter

from rebuttalflow.models.adaptation import (
    Action,
    ImpactAnalysisReport,
    ImpactedItem,
    ImpactType,
    Reason,
    Trigger,
)
from rebuttalflow.state.errors import StateError
from rebuttalflow.state.projection import Projection

Node = tuple[str, str]
Graph = dict[Node, dict[Node, Reason]]
TRIGGERS = TypeAdapter(Trigger)
IMPACT_TYPES = TypeAdapter(ImpactType)
ACTIONS: dict[ImpactType, Action] = {
    "issue": "reevaluate_strategy",
    "cluster": "reevaluate_strategy",
    "strategy": "reevaluate_strategy",
    "claim": "update_claim",
    "manuscript_change": "revise_manuscript",
    "response_block": "revise_draft",
    "audit": "rerun_audit",
    "approval": "reapprove",
}


def evidence_ref(ref: str) -> str | None:
    if ref.startswith("evidence:"):
        return ref.removeprefix("evidence:")
    return ref if re.fullmatch(r"E[0-9]+", ref) else None


def bindings(s: Projection) -> Graph:
    graph: Graph = defaultdict(dict)

    def link(source: Node, target: Node, why: Reason) -> None:
        graph[source][target] = why

    def inbound(target: Node, typ: str, keys: list[str], why: Reason) -> None:
        for k in keys:
            link((typ, k), target, why)

    for eid, e in s.research.evidence.items():
        for i in e.issue_ids:
            link(("evidence", eid), ("issue", i), "direct_evidence_link")
        if e.task_id:
            link(("evidence", eid), ("task", e.task_id), "shared_task_issue")
        for cid in e.claim_ids:
            link(("evidence", eid), ("claim", cid), "claim_status_changed")
        if e.external_source:
            for cid in e.external_source.claim_impacts:
                link(("evidence", eid), ("claim", cid), "claim_status_changed")
    for tid, t in s.tasks.items.items():
        for i in t.linked_issue_ids:
            link(("task", tid), ("issue", i), "shared_task_issue")
    for issue in s.issues.items.values():
        for eid in issue.evidence_ids:
            link(("evidence", eid), ("issue", issue.id), "direct_evidence_link")
    for cid, c in s.research.claims.items():
        for eid in c.supporting_evidence_ids + c.contradicting_evidence_ids:
            link(("evidence", eid), ("claim", cid), "claim_status_changed")
    for cl in s.clusters.items.values():
        if cl.status not in {"proposed", "confirmed"}:
            continue
        for i in cl.issue_ids:
            link(("issue", i), ("cluster", cl.cluster_id), "shared_cluster_issue")
            if cl.status == "confirmed":
                link(("cluster", cl.cluster_id), ("issue", i), "shared_cluster_issue")
    for st in s.strategies.items.values():
        n = ("strategy", st.strategy_id)
        if st.status not in {"rejected", "superseded"}:
            for i in st.issue_ids:
                link(("issue", i), n, "shared_task_issue")
                if st.status != "proposed":
                    link(n, ("issue", i), "shared_task_issue")
            if st.cluster_id:
                link(("cluster", st.cluster_id), n, "shared_cluster_issue")
            for t_id in st.linked_task_ids:
                link(("task", t_id), n, "shared_task_issue")
            for ref in st.existing_evidence_refs:
                if (ref_id := evidence_ref(ref)) is not None:
                    link(("evidence", ref_id), n, "direct_evidence_link")
    for m in s.manuscript_changes.items.values():
        n = ("manuscript_change", m.change_id)
        inbound(n, "issue", m.issue_ids, "manuscript_changed")
        inbound(n, "claim", m.claim_ids, "claim_status_changed")
        inbound(n, "strategy", m.strategy_ids, "strategy_superseded")
        for iid in m.issue_ids:
            inbound(("issue", iid), "claim", m.claim_ids, "claim_status_changed")
    for d in s.outer.drafts.values():
        n = ("response_block", d.block_id)
        inbound(n, "issue", d.issue_ids, "shared_task_issue")
        inbound(n, "claim", d.claim_ids, "claim_status_changed")
        inbound(n, "evidence", d.evidence_ids, "direct_evidence_link")
        inbound(n, "strategy", d.strategy_ids, "strategy_superseded")
        inbound(n, "manuscript_change", d.manuscript_change_ids, "manuscript_changed")
        # Older events treated all citations as claims about every question in
        # a letter. Retain their pinned impact IDs on replay. For new replies,
        # sources bind their own issues; a block-level citation binds the reply,
        # not unrelated questions that happen to share a reviewer.
        for iid in d.issue_ids if d.block_id not in s.source_scoped_drafts else []:
            inbound(("issue", iid), "evidence", d.evidence_ids, "direct_evidence_link")
            inbound(("issue", iid), "claim", d.claim_ids, "claim_status_changed")
        if d.block_id in s.audit_blocks or s.outer.audit:
            link(n, ("audit", "workspace"), "cross_reviewer_drift")
    for ticket in s.approvals.items.values():
        for k in ticket.response_block_ids:
            link(
                ("response_block", k),
                ("approval", ticket.approval_id),
                "cross_reviewer_drift",
            )

    return graph


def analyze_impact(
    projection: Projection, trigger_entity_type: str, trigger_entity_id: str
) -> ImpactAnalysisReport:
    return impact_from_bindings(
        projection,
        bindings(projection),
        TRIGGERS.validate_python(trigger_entity_type),
        trigger_entity_id,
    )


def impact_from_bindings(
    s: Projection, graph: Graph, kind: Trigger, key: str
) -> ImpactAnalysisReport:
    sources = {
        "evidence": s.research.evidence.keys(),
        "claim": s.research.claims.keys(),
        "strategy": s.strategies.items.keys(),
        "manuscript_change": s.manuscript_changes.items.keys(),
        "review_snapshot": {r.snapshot_id for r in s.outer.reviews},
    }
    if key not in sources[kind]:
        raise StateError(
            "not_found", kind, key, "Use a committed trigger identifier.", 2
        )
    start = (kind, key)
    first = dict(graph.get(start, {}))
    if kind == "review_snapshot":
        index = next(j for j, r in enumerate(s.outer.reviews) if r.snapshot_id == key)
        before = s.outer.reviews[index - 1].note_hashes if index else {}
        after = s.outer.reviews[index].note_hashes
        for issue in s.issues.items.values():
            if before.get(issue.source_note_id) != after.get(issue.source_note_id):
                first["issue", issue.id] = "shared_task_issue"
    elif kind in {"manuscript_change", "strategy"}:
        obj = (
            s.manuscript_changes.items[key]
            if kind == "manuscript_change"
            else s.strategies.items[key]
        )
        for i_id in obj.issue_ids:
            first["issue", i_id] = (
                "manuscript_changed"
                if kind == "manuscript_change"
                else "strategy_superseded"
            )
        if kind == "manuscript_change":
            for cid in s.manuscript_changes.items[key].claim_ids:
                first["claim", cid] = "manuscript_changed"
    seen: dict[Node, Reason] = {start: "direct_evidence_link"}
    queue: deque[Node] = deque([start])
    while queue:
        node = queue.popleft()
        neighbors = first if node == start else graph.get(node, {})
        for dest, why in sorted(neighbors.items()):
            if dest not in seen:
                seen[dest] = why
                queue.append(dest)
    reviewers = set[str]()
    items = []
    for (typ, k), why in sorted(seen.items()):
        if typ not in ACTIONS or (typ, k) == start:
            continue
        et = IMPACT_TYPES.validate_python(typ)
        reviewer = None
        if et == "issue":
            reviewer = s.get_issue(k).review_id
        elif et == "response_block":
            draft = s.outer.drafts[k]
            reviewer = draft.target_reviewer
            reviewers.update(s.get_issue(i).review_id for i in draft.issue_ids)
        if reviewer and reviewer != "general":
            reviewers.add(reviewer)
        items.append(
            ImpactedItem(
                entity_type=et,
                entity_id=k,
                reason=why,
                reviewer=reviewer,
                action_required=ACTIONS[et],
            )
        )
    basis = [
        (t, k, s.marks[(t, k)][2] if (t, k) in s.marks else None)
        for t, k in sorted(seen)
    ]
    times = [s.marks[n] for n in seen if n in s.marks]
    blocks = {k for t, k in seen if t == "response_block"}
    older = {
        k
        for k in blocks
        if s.seq("response_block", k) < s.seq(kind, key)
        or any(
            s.strategies.items[sid].status == "superseded"
            for sid in s.outer.drafts[k].strategy_ids
        )
    }
    conflicts = (
        ["Older response bindings: " + ", ".join(sorted(older))]
        if len(reviewers) > 1 and older and blocks - older
        else []
    )
    return ImpactAnalysisReport(
        impact_id="impact_"
        + sha256(
            json.dumps(
                [start, basis, [i.model_dump() for i in items]], sort_keys=True
            ).encode()
        ).hexdigest(),
        trigger_entity_type=kind,
        trigger_entity_id=key,
        affected_reviewers=sorted(reviewers),
        impacted_items=items,
        potential_conflicts=conflicts,
        computed_at=max(times)[1] if times else datetime(1970, 1, 1, tzinfo=UTC),
    )
