"""Typed, replayable records at the evidence, paper and workflow boundaries."""

from typing import Literal

from pydantic import BaseModel, Field

from rebuttalflow.models.claim import ClaimRecord
from rebuttalflow.models.dispatch import AgentDispatchRecord
from rebuttalflow.models.evidence import EvidenceRecord, EvidenceStatus
from rebuttalflow.models.paper import PaperBuild
from rebuttalflow.models.run import RunManifest
from rebuttalflow.models.workflow import Workflow
from rebuttalflow.state.experiment import TaskRecord, human
from rebuttalflow.state.machines import check_evidence

CHECKS = ("execution", "protocol", "metadata", "coverage", "fairness", "archives")


class ResearchState(BaseModel, extra="forbid"):
    last_event_id: str | None = None
    evidence: dict[str, EvidenceRecord] = Field(default_factory=dict)
    claims: dict[str, ClaimRecord] = Field(default_factory=dict)
    builds: list[PaperBuild] = Field(default_factory=list)
    workflow: Workflow = Field(default_factory=Workflow)


class ResearchChange(BaseModel, extra="forbid"):
    operation: Literal[
        "validate", "verify", "map", "confirm", "compile", "checkpoint", "handoff"
    ]
    evidence: EvidenceRecord | None = None
    claim: ClaimRecord | None = None
    build: PaperBuild | None = None
    workflow: Workflow | None = None
    dispatch: AgentDispatchRecord | None = None

    def apply(
        self,
        s: ResearchState,
        tasks: dict[str, TaskRecord],
        runs: dict[str, RunManifest],
        actor: str,
    ) -> None:
        field = {
            "validate": "evidence",
            "verify": "evidence",
            "map": "claim",
            "confirm": "claim",
            "compile": "build",
            "checkpoint": "workflow",
            "handoff": "dispatch",
        }[self.operation]
        if [
            k
            for k in ("evidence", "claim", "build", "workflow", "dispatch")
            if getattr(self, k) is not None
        ] != [field]:
            raise ValueError("research transaction payload does not match operation")
        if self.evidence:
            e = self.evidence
            old = s.evidence.get(e.evidence_id)
            if self.operation == "validate":
                t = tasks.get(e.task_id) if e.task_id else None
                if (
                    old
                    or e.version != 1
                    or e.human_verified
                    or not t
                    or e.protocol_hash != t.protocol_hash
                    or e.issue_ids != t.linked_issue_ids
                ):
                    raise ValueError("expected new evidence for the locked protocol")
                sources = [
                    r
                    for r in runs.values()
                    if r.task_id == t.task_id
                    and (
                        r.protocol_version == t.protocol_version
                        or r.protocol_hash == t.protocol_hash
                    )
                ]
                if [r.run_id for r in sources] != e.source_run_ids:
                    raise ValueError("cannot omit or substitute source runs")
                raw = e.model_copy(update={"validation_status": EvidenceStatus.RAW})
                check_evidence(raw, EvidenceStatus.VALIDATING)
                check_evidence(
                    raw.model_copy(
                        update={"validation_status": EvidenceStatus.VALIDATING}
                    ),
                    e.validation_status,
                    required_checks=CHECKS,
                    source_hashes={r.run_id: r.protocol_hash for r in sources},
                )
            else:
                human(actor)
                if (
                    not old
                    or old.validation_status != "validated"
                    or old.human_verified
                    or e
                    != old.model_copy(
                        update={"human_verified": True, "version": old.version + 1}
                    )
                ):
                    raise ValueError(
                        "verification cannot change evidence or validate a failed experiment"
                    )
            s.evidence[e.evidence_id] = e
        if self.claim:
            c = self.claim
            prior = s.claims.get(c.claim_id)
            support, contra = (
                set(c.supporting_evidence_ids),
                set(c.contradicting_evidence_ids),
            )
            if (
                c.version != (prior.version if prior else 0) + 1
                or support & contra
                or any(
                    eid not in s.evidence
                    or s.evidence[eid].validation_status != "validated"
                    for eid in support | contra
                )
            ):
                raise ValueError(
                    "claim requires distinct, validated evidence and a consecutive version"
                )
            if self.operation == "confirm":
                human(actor)
                if (
                    not prior
                    or not support | contra
                    or prior.confirmed_by
                    or c
                    != prior.model_copy(
                        update={"confirmed_by": actor, "version": c.version}
                    )
                    or any(not s.evidence[k].human_verified for k in support | contra)
                ):
                    raise ValueError(
                        "confirm the proposed mapping only after human evidence verification"
                    )
            elif c.confirmed_by:
                raise ValueError("mapping proposals cannot self-confirm")
            s.claims[c.claim_id] = c
            for k, e in s.evidence.items():
                ids = sorted(
                    x.claim_id
                    for x in s.claims.values()
                    if k in x.supporting_evidence_ids + x.contradicting_evidence_ids
                )
                if ids != e.claim_ids:
                    s.evidence[k] = e.model_copy(
                        update={"claim_ids": ids, "version": e.version + 1}
                    )
        if self.build:
            if self.build.version != len(s.builds) + 1 or any(
                b.build_id == self.build.build_id for b in s.builds
            ):
                raise ValueError("duplicate or nonconsecutive paper build")
            s.builds.append(self.build)
        if self.workflow:
            if self.workflow.version != s.workflow.version + 1:
                raise ValueError("nonconsecutive workflow checkpoint")
            s.workflow = self.workflow
