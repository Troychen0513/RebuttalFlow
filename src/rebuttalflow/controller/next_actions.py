"""Project-wide progress and decisions derived from one replay."""

from collections import Counter
from shlex import quote
from typing import Any

from rebuttalflow.state.projection import Projection
from rebuttalflow.state.staleness import evaluate_staleness


def proposed_versions(s: Projection) -> dict[str, dict[str, int]]:
    return {
        "issues": {
            k: i.version
            for k, i in s.issues.items.items()
            if i.status == "triaged" and not i.human_confirmed
        },
        "clusters": {
            k: c.version for k, c in s.clusters.items.items() if c.status == "proposed"
        },
        "strategies": {
            k: r.version
            for k, r in s.strategies.items.items()
            if r.status == "proposed" and not r.supersedes_strategy_id
        },
    }


def strategy_routes(s: Projection) -> dict[str, str]:
    routes = {}
    for key, st in sorted(s.strategies.items.items()):
        if st.status not in {"confirmed", "in_progress", "completed", "needs_revision"}:
            continue
        ids = set(st.issue_ids)
        has_result = any(
            ids.intersection(e.issue_ids)
            for e in s.research.evidence.values()
            if e.validation_status == "validated"
        )
        has_edit = any(
            ids.intersection(m.issue_ids) and m.status not in {"stale", "reverted"}
            for m in s.manuscript_changes.items.values()
        )
        local = any(a.requires_task for a in st.required_actions) or bool(
            st.linked_task_ids
        )
        local = local or any(
            ids <= set(t.linked_issue_ids) for t in s.tasks.items.values()
        )
        kind = st.strategy_type
        steps = {a.action_type for a in st.required_actions}
        route = "draft"
        if kind == "limitation" and not all(
            s.get_issue(i).disposition == "limitation_acknowledged" for i in ids
        ):
            route = "disposition"
        elif (
            kind == "writing" or kind == "mixed" and "writing" in steps
        ) and not has_edit:
            route = "manuscript"
        elif kind in {"analysis", "experiment", "mixed"} and local and not has_result:
            route = "local_task"
        elif (
            (
                kind in {"experiment", "analysis"}
                or kind == "mixed"
                and steps & {"experiment", "analysis"}
            )
            and not has_result
            and not st.existing_evidence_refs
        ):
            route = "external_result"
        routes[key] = route
    return routes


def compute_next_actions(projection: Projection) -> dict[str, Any]:
    s = projection
    report = evaluate_staleness(s)
    # Retired bindings remain inspectable in 'stale', but cannot be refreshed.
    # Do not make a superseded approval a permanent blocker for its replacement.
    stale = [
        i
        for i in report.items
        if not (
            i.entity_type == "approval"
            and s.approvals.items[i.entity_id].status in {"invalidated", "submitted"}
            or i.entity_type == "critic"
            and any(
                c.dispatch_id == i.entity_id
                and c.version < s.outer.drafts[c.block_id].version
                for c in s.outer.critiques
            )
            or i.entity_type == "strategy"
            and s.strategies.items[i.entity_id].status in {"superseded", "rejected"}
            or i.entity_type == "manuscript_change"
            and s.manuscript_changes.items[i.entity_id].status == "reverted"
        )
    ]
    routes = strategy_routes(s)
    actions: list[dict[str, str]] = []
    order = ("blocker", "gate_required", "stale_fix", "executable", "ready_to_submit")

    def add(priority: str, target: str, label: str, command: str) -> None:
        actions.append(
            {
                "priority": priority,
                "target": target,
                "label": label,
                "command": "rebuttal " + command,
            }
        )

    issues = [i for i in s.issues.items.values() if i.status != "rejected"]
    for i in issues:
        if i.status in {"blocked", "needs_human_review"}:
            add("blocker", i.id, "Review blocked issue", "issue show " + quote(i.id))
    if any(proposed_versions(s).values()):
        add(
            "gate_required",
            "plan",
            "Review the proposed plan",
            'plan confirm --all-proposed --actor human:NAME --reason "Reviewed plan"',
        )
    for r in s.reevaluations.items.values():
        if r.status == "proposed":
            add(
                "gate_required",
                r.reevaluation_id,
                "Review evidence and decide (Gate 2)",
                f'adapt confirm {quote(r.reevaluation_id)} --expected-version {r.version} --actor human:NAME --reason "Reviewed evidence"',
            )
    for kind, key in sorted({(i.entity_type, i.entity_id) for i in stale}):
        add("stale_fix", key, "Refresh " + kind, "stale")
    for eid, strategies in report.pending_decisions.items():
        if not any(
            r.status == "proposed" and eid in r.trigger_evidence_ids
            for r in s.reevaluations.items.values()
        ):
            add(
                "gate_required",
                eid,
                "Gate 2: review evidence for "
                + (", ".join(strategies) or "an unplanned issue"),
                "adapt propose --file adaptation.json --actor agent:planner",
            )
    for sid, route in routes.items():
        st = s.strategies.items[sid]
        iid = quote(st.issue_ids[0])
        command = {
            "manuscript": f'manuscript sync EDIT --issue {iid} --strategy {quote(sid)} --summary "Describe change" --actor agent:author',
            "external_result": f"evidence import --file result.csv --issue {iid} --actor agent:analyst",
            "disposition": f'issue disposition {iid} limitation_acknowledged --actor human:NAME --expected-version {s.get_issue(st.issue_ids[0]).version} --reason "State limitation"',
            "local_task": "workflow run"
            if s.research.workflow.status == "new"
            else "workflow resume",
        }.get(route)
        if command:
            add("executable", sid, route.replace("_", " ").capitalize(), command)
    if not s.outer.reviews:
        add(
            "executable",
            "reviews",
            "Import reviewer text",
            "review import-text reviews.md",
        )
    elif not issues:
        add(
            "executable",
            "issues",
            "Propose quote-anchored issues",
            "issue triage --file triage.json --actor agent:planner --reason Triage",
        )
    for i in issues:
        if i.human_confirmed and not i.response_block_id:
            add("executable", i.id, "Prepare reviewer reply", "draft generate")
    if s.outer.drafts and not actions:
        if s.outer.audit and s.outer.audit.passed:
            add(
                "ready_to_submit",
                "replies",
                "Review local export (not publication)",
                "export",
            )
        else:
            add("executable", "replies", "Check replies", "audit")
    return {
        "historical_stale_count": len(report.items) - len(stale),
        "strategy_routes": routes,
        "pending_decisions": report.pending_decisions,
        "progress": {
            "issues": {
                "total": len(issues),
                "confirmed": sum(i.human_confirmed for i in issues),
            },
            "plan": {
                "strategies": len(s.strategies.items),
                "tasks": len(s.tasks.items),
                "proposed": sum(len(v) for v in proposed_versions(s).values()),
            },
            "evidence_and_edits": {
                "results": len(s.research.evidence),
                "edits": len(s.manuscript_changes.items),
            },
            "replies": {
                "drafts": len(s.outer.drafts),
                "covered_issues": sum(bool(i.response_block_id) for i in issues),
            },
        },
        "stale_count": len({(i.entity_type, i.entity_id) for i in stale}),
        "stale_reasons": dict(Counter(i.reason for i in stale)),
        "next_actions": sorted(
            actions, key=lambda a: (order.index(a["priority"]), a["target"], a["label"])
        ),
    }
