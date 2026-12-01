"""Replayable W1 commands. Validate the entire locked projection before appending an event."""

import hashlib
from collections.abc import Collection, Iterable
from typing import Annotated, Any, Literal, TypeVar

from pydantic import BaseModel, Field, JsonValue

from rebuttalflow.models.adaptation import StrategyReevaluation
from rebuttalflow.models.cluster import IssueCluster
from rebuttalflow.models.events import StateEvent
from rebuttalflow.models.evidence import EvidenceRecord
from rebuttalflow.models.issue import IssueStatus
from rebuttalflow.models.manuscript import ManuscriptChange
from rebuttalflow.models.project import ProjectManifest
from rebuttalflow.models.response import DraftInput, ResponseBlock
from rebuttalflow.models.strategy import ResponseStrategy
from rebuttalflow.state.errors import StateError
from rebuttalflow.state.errors import check_version as version
from rebuttalflow.state.experiment import human
from rebuttalflow.state.impact import analyze_impact, evidence_ref
from rebuttalflow.state.machines import check_domain
from rebuttalflow.state.projection import Projection, project_ticket
from rebuttalflow.state.staleness import evaluate_staleness

Kind = Literal["cluster", "strategy", "manuscript_change", "reevaluation"]
Record = IssueCluster | ResponseStrategy | ManuscriptChange | StrategyReevaluation
MODELS: dict[str, type[Record]] = {
    "cluster": IssueCluster,
    "strategy": ResponseStrategy,
    "manuscript_change": ManuscriptChange,
    "reevaluation": StrategyReevaluation,
}
IDS = {
    "cluster": "cluster_id",
    "strategy": "strategy_id",
    "manuscript_change": "change_id",
    "reevaluation": "reevaluation_id",
}
DOMAIN_TYPES = set(MODELS) | {"plan", "project", "evidence"}


class Command(BaseModel, extra="forbid"):
    seed: ProjectManifest | None = None
    expected_version: int = Field(ge=0, strict=True)
    data: dict[str, JsonValue]
    attachment: str | None = None


class Plan(BaseModel, extra="forbid"):
    issues: dict[str, Annotated[int, Field(strict=True, ge=1)]] = Field(
        default_factory=dict
    )
    clusters: dict[str, Annotated[int, Field(strict=True, ge=1)]] = Field(
        default_factory=dict
    )
    strategies: dict[str, Annotated[int, Field(strict=True, ge=1)]] = Field(
        default_factory=dict
    )


def require(ok: object, field: str, reason: str) -> None:
    if not ok:
        raise StateError(
            "invalid_proposal",
            field,
            reason,
            "Inspect the current records and revise the proposal.",
            2,
        )


def refs(keys: Iterable[str], available: Collection[str], field: str) -> None:
    ids = list(keys)
    missing = set(ids) - set(available)
    require(
        not missing and len(ids) == len(set(ids)),
        field,
        f"Unknown or duplicate references: {sorted(missing)}",
    )


def validate_draft_refs(s: Projection, d: DraftInput | ResponseBlock) -> None:
    refs(d.strategy_ids, s.strategies.items, "strategy_ids")
    refs(d.manuscript_change_ids, s.manuscript_changes.items, "manuscript_change_ids")
    refs(d.disposition_summary, d.issue_ids, "disposition_summary")
    refs(d.claim_ids, s.research.claims, "claim_ids")
    refs(d.evidence_ids, s.research.evidence, "evidence_ids")
    for sid in d.strategy_ids:
        st = s.strategies.items[sid]
        require(
            st.status not in {"proposed", "superseded", "rejected"}
            and set(st.issue_ids).intersection(d.issue_ids),
            "strategy_ids",
            "Draft requires a confirmed strategy covering its issues",
        )
    for mid in d.manuscript_change_ids:
        m = s.manuscript_changes.items[mid]
        require(
            m.status not in {"stale", "reverted"}
            and set(m.issue_ids).intersection(d.issue_ids),
            "manuscript_change_ids",
            "Choose a current edit covering this response",
        )


def records(s: Projection, kind: str) -> dict[str, Any]:
    if kind == "cluster":
        return s.clusters.items
    if kind == "strategy":
        return s.strategies.items
    if kind == "manuscript_change":
        return s.manuscript_changes.items
    if kind == "reevaluation":
        return s.reevaluations.items
    raise StateError(
        "invalid_entity", "entity_type", kind, "Choose a project entity.", 2
    )


def store(s: Projection, r: Record, e: StateEvent) -> None:
    if isinstance(r, IssueCluster):
        s.clusters.items[r.cluster_id] = r
        s.clusters.last_event_id = e.event_id
        s.mark("cluster", r.cluster_id, e)
    elif isinstance(r, ResponseStrategy):
        s.strategies.items[r.strategy_id] = r
        s.strategies.last_event_id = e.event_id
        s.mark("strategy", r.strategy_id, e)
    elif isinstance(r, ManuscriptChange):
        s.manuscript_changes.items[r.change_id] = r
        s.manuscript_changes.last_event_id = e.event_id
        s.mark("manuscript_change", r.change_id, e)
    else:
        s.reevaluations.items[r.reevaluation_id] = r
        s.reevaluations.last_event_id = e.event_id
        s.mark("reevaluation", r.reevaluation_id, e)


T = TypeVar("T", bound=BaseModel)


def revised(old: T, **fields: object) -> T:
    values = old.model_dump()
    return type(old).model_validate(
        {**values, "version": values["version"] + 1, **fields}
    )


def reeval_basis(s: Projection, ids: list[str]) -> str:
    reports = [analyze_impact(s, "evidence", k).impact_id for k in sorted(ids)]
    return (
        reports[0]
        if len(reports) == 1
        else "impact_" + hashlib.sha256("|".join(reports).encode()).hexdigest()
    )


def validate_links(s: Projection, r: Record) -> None:
    if isinstance(r, StrategyReevaluation):
        refs([r.strategy_id], s.strategies.items, "strategy_id")
        st = s.strategies.items[r.strategy_id]
        version(st.version, r.strategy_version, r.strategy_id)
        require(
            st.status in {"confirmed", "in_progress", "needs_revision", "completed"},
            "strategy_id",
            "Reevaluate an active decision",
        )
        refs(r.trigger_evidence_ids, s.research.evidence, "trigger_evidence_ids")
        refs(r.claim_impacts, s.research.claims, "claim_impacts")
        refs(r.proposed_task_ids, s.tasks.items, "proposed_task_ids")
        for eid in r.trigger_evidence_ids:
            ev = s.research.evidence[eid]
            if ev.external_source:
                require(
                    all(
                        r.claim_impacts.get(k) == v
                        for k, v in ev.external_source.claim_impacts.items()
                    ),
                    "claim_impacts",
                    "Account for every explicit source classification; split incompatible evidence judgments",
                )
            if set(r.claim_impacts.values()) & {"supports", "refutes"}:
                require(
                    ev.validation_status == "validated",
                    "trigger_evidence_ids",
                    "Unvalidated runs cannot support or refute a claim",
                )
            report = analyze_impact(s, "evidence", eid)
            require(
                any(
                    i.entity_type == "strategy" and i.entity_id == r.strategy_id
                    for i in report.impacted_items
                ),
                "trigger_evidence_ids",
                "Evidence does not affect this strategy",
            )
        if r.impact_id != reeval_basis(s, r.trigger_evidence_ids):
            raise StateError(
                "version_conflict",
                "impact_id",
                "Impact basis changed",
                "Review the current report and rebase the proposal.",
                3,
            )
        require(
            (r.verdict == "needs_strategy_pivot") == bool(r.proposed_strategy_id),
            "verdict",
            "Pivot requires exactly one replacement strategy",
        )
        if r.proposed_strategy_id:
            new = s.strategies.items.get(r.proposed_strategy_id)
            require(
                new
                and new.status == "proposed"
                and new.supersedes_strategy_id == r.strategy_id,
                "proposed_strategy_id",
                "Replacement must be a proposal for this predecessor",
            )
        return
    refs(r.issue_ids, s.issues.items, "issue_ids")
    if isinstance(r, ResponseStrategy):
        refs(r.linked_task_ids, s.tasks.items, "linked_task_ids")
        refs(
            [
                k
                for ref in r.existing_evidence_refs
                if (k := evidence_ref(ref)) is not None
            ],
            s.research.evidence,
            "existing_evidence_refs",
        )
        if r.cluster_id:
            cl = s.clusters.items.get(r.cluster_id)
            require(
                cl
                and cl.status in {"proposed", "confirmed"}
                and set(r.issue_ids) <= set(cl.issue_ids),
                "cluster_id",
                "Choose a current cluster containing these issues",
            )
        if r.supersedes_strategy_id:
            old = s.strategies.items.get(r.supersedes_strategy_id)
            require(
                old
                and old.status
                in {"confirmed", "in_progress", "needs_revision", "completed"}
                and old.strategy_id != r.strategy_id
                and set(old.issue_ids) == set(r.issue_ids),
                "supersedes_strategy_id",
                "Replacement must cover its active predecessor",
            )
    elif isinstance(r, ManuscriptChange):
        refs(r.claim_ids, s.research.claims, "claim_ids")
        refs(r.strategy_ids, s.strategies.items, "strategy_ids")
        require(
            all(
                s.strategies.items[k].status not in {"superseded", "rejected"}
                for k in r.strategy_ids
            ),
            "strategy_ids",
            "Choose current strategies",
        )
        if r.build_id:
            refs([r.build_id], {b.build_id for b in s.research.builds}, "build_id")
        if r.status in {"compiled", "verified"}:
            require(
                any(
                    b.build_id == r.build_id and b.succeeded and b.pdf_sha256
                    for b in s.research.builds
                ),
                "build_id",
                "A successful registered build is required",
            )


def pointers(
    s: Projection, ids: list[str], field: str, key: str, active: bool, e: StateEvent
) -> None:
    for i in ids:
        old = s.get_issue(i)
        prior = getattr(old, field)
        if active:
            require(
                prior in {None, key}, field, "Issue already has another active binding"
            )
        elif prior != key:
            continue
        s.issues.items[i] = revised(old, **{field: key if active else None})
        s.issues.last_event_id = e.event_id


def transition(
    s: Projection,
    kind: str,
    key: str,
    target: str,
    e: StateEvent,
    *,
    pivot: bool = False,
    build: str | None = None,
) -> Record:
    refs([key], records(s, kind), kind)
    old: Record = records(s, kind)[key]
    check_domain(kind, old.status, target, e.actor)
    decision = {"actor": e.actor, "reason": e.reason, "decided_at": e.timestamp}
    fields: dict[str, object] = {"status": target}
    if isinstance(old, IssueCluster):
        pointers(s, old.issue_ids, "cluster_id", key, target == "confirmed", e)
        fields["human_confirmed"] = target == "confirmed" or old.human_confirmed
    elif isinstance(old, ResponseStrategy):
        if target == "confirmed":
            if not pivot:
                validate_links(s, old)
            require(
                not old.supersedes_strategy_id or pivot,
                "strategy",
                "Use Gate 2 for a replacement",
            )
            if old.cluster_id:
                require(
                    s.clusters.items[old.cluster_id].status == "confirmed",
                    "cluster_id",
                    "Confirm the cluster in Gate 1",
                )
            pointers(s, old.issue_ids, "active_strategy_id", key, True, e)
            fields["human_decision"] = decision
        elif target == "superseded":
            require(pivot, "strategy", "Supersede only with an activated replacement")
            pointers(s, old.issue_ids, "active_strategy_id", key, False, e)
        elif target == "rejected":
            fields["human_decision"] = decision
    elif isinstance(old, ManuscriptChange):
        if build:
            fields["build_id"] = build
        if target not in {"stale", "reverted"}:
            validate_links(s, revised(old, **fields))
    else:
        fields["human_decision"] = decision
        if target == "confirmed":
            validate_links(s, old)
            for eid in old.trigger_evidence_ids:
                for item in analyze_impact(s, "evidence", eid).impacted_items:
                    if item.entity_type == "manuscript_change":
                        m = s.manuscript_changes.items[item.entity_id]
                        if m.status in {"applied", "compiled", "verified"}:
                            transition(s, "manuscript_change", m.change_id, "stale", e)
            if old.proposed_strategy_id:
                # Validate the successor while its predecessor is still active.
                new = s.strategies.items[old.proposed_strategy_id]
                validate_links(s, new)
                transition(s, "strategy", old.strategy_id, "superseded", e, pivot=True)
                transition(s, "strategy", new.strategy_id, "confirmed", e, pivot=True)
            for cid, impact in old.claim_impacts.items():
                if impact not in {"refutes", "supports"}:
                    continue
                c = s.research.claims[cid]
                support = set(c.supporting_evidence_ids)
                contra = set(c.contradicting_evidence_ids)
                yes, no = (
                    (contra, support) if impact == "refutes" else (support, contra)
                )
                yes.update(old.trigger_evidence_ids)
                no.difference_update(old.trigger_evidence_ids)
                s.research.claims[cid] = revised(
                    c,
                    supporting_evidence_ids=sorted(support),
                    contradicting_evidence_ids=sorted(contra),
                    confirmed_by=None,
                )
                s.mark("claim", cid, e)
                for eid in old.trigger_evidence_ids:
                    ev = s.research.evidence[eid]
                    if cid not in ev.claim_ids:
                        s.research.evidence[eid] = revised(
                            ev, claim_ids=sorted([*ev.claim_ids, cid])
                        )
                s.research.last_event_id = e.event_id
    result = revised(old, **fields)
    store(s, result, e)
    return result


def gate_one(s: Projection, plan: Plan, e: StateEvent) -> None:
    human(e.actor)
    require(
        plan.issues or plan.clusters or plan.strategies,
        "plan",
        "Select at least one proposal",
    )
    for kind, pins in [
        ("issue", plan.issues),
        ("cluster", plan.clusters),
        ("strategy", plan.strategies),
    ]:
        table = s.issues.items if kind == "issue" else records(s, kind)
        refs(pins, table, kind)
        for k, v in pins.items():
            version(table[k].version, v, k)
    for k in sorted(plan.issues):
        i = s.get_issue(k)
        require(
            i.status == "triaged"
            and not i.human_confirmed
            and i.route
            and i.source_hash
            and s.outer.reviews
            and i.source_hash == s.outer.reviews[-1].note_hashes.get(i.source_note_id),
            k,
            "Confirm current, quote-verified triage",
        )
        s.issues.items[k] = revised(i, human_confirmed=True)
        s.issues.last_event_id = e.event_id
        s.mark("issue", k, e)
    for kind, keys in [("cluster", plan.clusters), ("strategy", plan.strategies)]:
        for k in sorted(keys):
            transition(s, kind, k, "confirmed", e)


def invalidate(s: Projection, e: StateEvent) -> None:
    if not (
        s.outer.audit
        or any(t.status == "ready" for t in s.approvals.items.values())
        or any(d.audit_passed for d in s.outer.drafts.values())
    ):
        return
    stale = {
        i.entity_id
        for i in evaluate_staleness(s).items
        if i.entity_type == "response_block"
    }
    if not stale:
        return
    for ticket in list(s.approvals.items.values()):
        if ticket.status == "ready" and stale.intersection(ticket.response_block_ids):
            project_ticket(
                s, ticket.model_copy(update={"status": "invalidated"}), e.event_id
            )
    s.outer.audit = None
    for k in sorted(stale):
        d = s.outer.drafts[k]
        s.outer.drafts[k] = d.model_copy(update={"audit_passed": False})
        for iid in d.issue_ids:
            i = s.get_issue(iid)
            if i.status == "audited":
                s.issues.items[iid] = revised(i, status=IssueStatus.DRAFTED)
                s.issues.last_event_id = e.event_id
    s.outer.last_event_id = e.event_id


def apply_domain(s: Projection, e: StateEvent) -> None:
    cmd = Command.model_validate(e.payload)
    kind, key, op = e.entity_type, e.entity_id, e.new_state
    require(
        e.action == "update" and e.old_state == str(cmd.expected_version),
        "event",
        "Inconsistent W1 envelope",
    )
    data = cmd.data
    require(cmd.seed is None or kind == "project", "seed", "Unexpected project seed")
    require(
        cmd.attachment is None
        or (kind, op) in {("manuscript_change", "propose"), ("evidence", "import")},
        "attachment",
        "Unexpected attachment",
    )
    if kind == "project" and op == "metadata":
        if cmd.expected_version or e.actor != "controller":
            human(e.actor)
        m = ProjectManifest.model_validate(data)
        if cmd.seed:
            require(
                not s.project and cmd.seed.version == 1,
                "project",
                "Unexpected initialization seed",
            )
            s.project = cmd.seed
        version(s.project.version if s.project else 0, cmd.expected_version, key)
        require(
            m.project_id == key
            and (
                not s.project
                or (s.project.project_id, s.project.created_at) == (key, m.created_at)
            )
            and m.version == cmd.expected_version + 1,
            "project",
            "Immutable identity or nonconsecutive version",
        )
        if m.active_snapshot_id:
            refs(
                [m.active_snapshot_id],
                {r.snapshot_id for r in s.outer.reviews},
                "active_snapshot_id",
            )
        s.project = m
        s.mark("project", key, e)
    elif kind == "plan" and op == "confirm":
        require(
            cmd.expected_version == 0 and key == "workspace",
            "plan",
            "Batch uses per-record versions",
        )
        gate_one(s, Plan.model_validate(data), e)
    elif kind == "issue" and op == "disposition":
        human(e.actor)
        i = s.get_issue(key)
        version(i.version, cmd.expected_version, key)
        require(
            set(data) <= {"disposition", "disposition_reason"}
            and "disposition" in data,
            key,
            "Only disposition fields are editable",
        )
        s.issues.items[key] = revised(i, **data)
        s.issues.last_event_id = e.event_id
    elif kind == "evidence" and op == "import":
        ev = EvidenceRecord.model_validate(data)
        src = ev.external_source
        version(
            s.research.evidence[key].version if key in s.research.evidence else 0,
            cmd.expected_version,
            key,
        )
        require(
            src
            and cmd.attachment is not None
            and src.imported_at == e.timestamp
            and src.imported_by == e.actor
            and ev.evidence_id == key
            and ev.validation_status == "validated"
            and not ev.human_verified
            and not ev.claim_ids
            and ev.version == 1
            and cmd.expected_version == 0,
            key,
            "Invalid external provenance or overwrite",
        )
        assert src and cmd.attachment is not None
        require(
            src.file_sha256
            == "sha256:" + hashlib.sha256(cmd.attachment.encode()).hexdigest(),
            key,
            "Imported bytes differ from digest",
        )
        refs(ev.issue_ids, s.issues.items, "issue_ids")
        refs(src.claim_impacts, s.research.claims, "claim_impacts")
        s.research.evidence[key] = ev
        for iid in ev.issue_ids:
            issue = s.get_issue(iid)
            s.issues.items[iid] = revised(
                issue, evidence_ids=[*issue.evidence_ids, key]
            )
        s.issues.last_event_id = e.event_id
        s.research.last_event_id = e.event_id
        s.external_text[key] = cmd.attachment
        s.mark("evidence", key, e)
    elif kind in MODELS:
        prior = records(s, kind).get(key)
        version(prior.version if prior else 0, cmd.expected_version, key)
        if op == "propose":
            require(
                not any(
                    k != key and k.casefold() == key.casefold()
                    for k in records(s, kind)
                ),
                key,
                "Identifier collides on case-insensitive filesystems",
            )
            r = MODELS[kind].model_validate(data)
            require(
                getattr(r, IDS[kind]) == key
                and r.status == "proposed"
                and not getattr(r, "human_confirmed", False)
                and not getattr(r, "human_decision", None)
                and (not prior or prior.status == "proposed")
                and r.version == cmd.expected_version + 1,
                key,
                "Only a consecutive, unconfirmed proposal can be edited",
            )
            validate_links(s, r)
            if isinstance(prior, StrategyReevaluation):
                require(
                    isinstance(r, StrategyReevaluation)
                    and r.strategy_id == prior.strategy_id
                    and set(prior.trigger_evidence_ids) <= set(r.trigger_evidence_ids)
                    and all(
                        r.claim_impacts.get(k) == v
                        for k, v in prior.claim_impacts.items()
                        if v != "supports"
                    ),
                    key,
                    "Do not remove an adverse finding from an existing proposal",
                )
            if cmd.attachment is not None:
                require(
                    isinstance(r, ManuscriptChange)
                    and r.diff_ref == f"manuscript/changes/{key}.v{r.version}.diff",
                    "diff_ref",
                    "Invalid diff binding",
                )
                assert isinstance(r, ManuscriptChange) and r.diff_ref
                s.diffs[r.diff_ref] = cmd.attachment
                s.mark("diff", r.diff_ref, e)
            store(s, r, e)
        else:
            require(
                set(data) <= ({"build_id"} if kind == "manuscript_change" else set()),
                key,
                "Unexpected transition fields",
            )
            build = data.get("build_id")
            require(
                build is None or isinstance(build, str),
                "build_id",
                "Expected identifier",
            )
            transition(
                s, kind, key, op, e, build=build if isinstance(build, str) else None
            )
    else:
        raise ValueError("Unknown W1 command")
    if kind != "project":
        invalidate(s, e)
    s.event_count += 1
