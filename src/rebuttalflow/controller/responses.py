import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from rebuttalflow.controller.artifacts import (
    digest,
    draft_name,
    read_raw,
    workspace_file,
)
from rebuttalflow.controller.evidence_ctrl import current
from rebuttalflow.controller.paper_ctrl import intact
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.reviews import check_version, invalid, latest
from rebuttalflow.models.audit import AuditReport, CriticRecord, Finding
from rebuttalflow.models.claim import ClaimRecord
from rebuttalflow.models.config import VenueConfig
from rebuttalflow.models.evidence import Evidence
from rebuttalflow.models.issue import IssueStatus
from rebuttalflow.models.paper import PaperBuild
from rebuttalflow.models.response import DraftInput, RegisteredDraft
from rebuttalflow.models.review import ArchiveEntry, ReviewData
from rebuttalflow.state.domain import refs, validate_draft_refs
from rebuttalflow.state.outer import Change, VersionedIssue
from rebuttalflow.state.snapshot import Projection
from rebuttalflow.state.staleness import evaluate_staleness


@dataclass
class AuditInput:
    venue: VenueConfig
    archive: ArchiveEntry
    issues: dict[str, VersionedIssue]
    drafts: list[RegisteredDraft]
    files: dict[str, str | None]
    evidence: dict[str, Evidence]
    strict_research: bool = False
    build: PaperBuild | None = None
    pdf_intact: bool = False
    claims: dict[str, ClaimRecord] = field(default_factory=dict)
    require_claim_checks: bool = False
    response_only: bool = False
    lightweight_paper: bool = False
    workspace_findings: list[Finding] = field(default_factory=list)

    @property
    def requires_build(self) -> bool:
        return (
            self.strict_research
            and not self.lightweight_paper
            and (not self.response_only or self.build is not None)
        )


def review_basis(s: Projection, block: str) -> str:
    draft = s.outer.drafts[block]
    # Lifecycle counters change during audit/approval without changing the science.
    return "sha256:" + digest(
        [
            latest(s).snapshot_id,
            draft.version,
            s.research.builds[-1].build_id if s.research.builds else None,
            [
                s.get_issue(k_issue).model_dump(
                    mode="json",
                    exclude={
                        "version",
                        "status",
                        "resume_from",
                        *(
                            k
                            for k in (
                                "cluster_id",
                                "active_strategy_id",
                                "disposition",
                                "disposition_reason",
                            )
                            if getattr(s.get_issue(k_issue), k) is None
                        ),
                    },
                )
                for k_issue in draft.issue_ids
            ],
            {k: c.model_dump(mode="json") for k, c in s.research.claims.items()},
            {
                k: e.model_dump(
                    mode="json",
                    exclude={"provenance_kind", "external_source"}
                    if e.provenance_kind == "local_controlled"
                    else set(),
                )
                for k, e in s.research.evidence.items()
            },
        ]
    )


class Responses:
    def __init__(self, project: Project):
        self.project = project

    def _strict(self, s: Projection) -> bool:
        return bool(
            s.research.builds
            or s.research.workflow.status != "new"
            or s.research.evidence
            or s.research.claims
            or self.project.validate_config().paths.main_tex
            or s.tasks.items
        )

    def _evidence(self, s: Projection) -> dict[str, Evidence]:
        if self._strict(s):
            return {
                k: e
                for k, e in s.research.evidence.items()
                if current(self.project.workspace, s, e)
            }
        root = workspace_file(self.project.workspace, "evidence")
        result = {}
        for path in sorted(root.glob("E*/evidence.json")):
            safe = workspace_file(
                self.project.workspace,
                str(path.relative_to(self.project.workspace.root)),
            )
            try:
                record = Evidence.model_validate_json(safe.read_bytes())
            except ValidationError:
                # An invalid record is not evidence; a reference to it must fail the linter.
                continue
            if record.evidence_id != path.parent.name or not re.fullmatch(
                r"E[0-9]{3,}", record.evidence_id
            ):
                continue
            if record.provenance_kind == "local_controlled":
                result[record.evidence_id] = record
        return result

    def context(
        self, *, dry_run: bool = False
    ) -> tuple[
        ArchiveEntry,
        ReviewData,
        list[VersionedIssue],
        dict[str, Evidence],
        dict[str, int],
    ]:
        with self.project.session(dry_run=dry_run) as state:
            entry = latest(state)
            eligible = [
                i
                for i in state.issues.items.values()
                if i.human_confirmed
                and i.source_hash == entry.note_hashes.get(i.source_note_id)
                and i.status
                not in {"rejected", "needs_human_review", "blocked", "closed"}
            ]
            ids = {k for i in eligible for k in i.evidence_ids}
            ids.update(
                k
                for d in state.outer.drafts.values()
                if set(d.issue_ids) & {i.id for i in eligible}
                for k in d.evidence_ids
            )
            return (
                entry,
                read_raw(self.project.workspace, entry),
                eligible,
                {
                    k: v
                    for k, v in self._evidence(state).items()
                    if k in ids and v.validation_status == "validated"
                },
                {k: d.version for k, d in state.outer.drafts.items()},
            )

    def register(
        self,
        data: DraftInput,
        version: int,
        actor: str,
        reason: str,
        *,
        dry_run: bool = False,
    ) -> RegisteredDraft:
        with self.project.session(write=True, dry_run=dry_run) as state:
            entry = latest(state)
            old = state.outer.drafts.get(data.block_id)
            if (
                old
                and old.approval_id
                and state.approvals.items[old.approval_id].status != "ready"
            ):
                raise invalid(
                    "approval", "Cannot revise a reserved or published response"
                )
            check_version(old.version if old else 0, version, data.block_id)
            if (
                self._strict(state)
                or state.strategies.items
                or state.clusters.items
                or data.strategy_ids
                or data.manuscript_change_ids
                or data.disposition_summary
            ):
                validate_draft_refs(state, data)
            else:
                # Historical Phase 1 drafts may cite file-only evidence; the audit checks it.
                refs(data.claim_ids, state.research.claims, "claim_ids")
            path = draft_name(data.target_reviewer)
            if (old and path != old.draft_path) or any(
                d.draft_path.casefold() == path.casefold()
                and d.block_id != data.block_id
                for d in state.outer.drafts.values()
            ):
                raise invalid(
                    "target_reviewer", "Use one stable response block per target"
                )
            workspace_file(self.project.workspace, path)
            if len(data.issue_ids) != len(set(data.issue_ids)):
                raise invalid("issue_ids", "Duplicate issue mapping")
            touched = set(data.issue_ids).union(old.issue_ids if old else [])
            if touched != data.issue_versions.keys():
                raise invalid(
                    "issue_versions",
                    "Pin each added, retained and removed issue version from the author context or issue show",
                )
            changes = []
            for key in data.issue_ids:
                i = state.get_issue(key)
                if (
                    not i.human_confirmed
                    or not i.source_hash
                    or i.source_hash != entry.note_hashes.get(i.source_note_id)
                    or i.status
                    not in {
                        "triaged",
                        "planned",
                        "in_progress",
                        "evidence_ready",
                        "drafted",
                        "audited",
                        "approved",
                    }
                ):
                    raise StateError(
                        "confirmation_required",
                        key,
                        "Issue is not current and confirmed for drafting",
                        "Review, triage and confirm the current note first.",
                        5,
                    )
                if data.target_reviewer not in {
                    "general",
                    i.review_id,
                } or i.response_block_id not in {None, data.block_id}:
                    raise invalid(
                        key, "Reviewer or existing response mapping does not match"
                    )
                changes.append(
                    i.model_copy(
                        update={
                            "version": i.version + 1,
                            "status": IssueStatus.DRAFTED,
                            "response_block_id": data.block_id,
                        }
                    )
                )
            for key in sorted(set(old.issue_ids if old else []) - set(data.issue_ids)):
                i = state.get_issue(key)
                if i.response_block_id == data.block_id:
                    changes.append(
                        i.model_copy(
                            update={
                                "version": i.version + 1,
                                "status": IssueStatus.DRAFTED
                                if i.status == "approved"
                                else IssueStatus.IN_PROGRESS
                                if i.status in {"drafted", "audited"}
                                else i.status,
                                "response_block_id": None,
                            }
                        )
                    )
            for key, expected in data.issue_versions.items():
                check_version(state.get_issue(key).version, expected, key)
            draft = RegisteredDraft(
                **data.model_dump(exclude={"issue_versions"}),
                version=version + 1,
                draft_path=path,
            )
            self.project.commit_outer(
                state,
                Change(
                    operation="register",
                    draft=draft,
                    issues=changes,
                    source_scoped=True,
                ),
                actor,
                reason,
                dry_run=dry_run,
            )
            return draft

    def inputs(self, state: Projection) -> AuditInput:
        entry = latest(state)
        read_raw(self.project.workspace, entry)
        files = {}
        for draft in state.outer.drafts.values():
            path = workspace_file(self.project.workspace, draft.draft_path)
            try:
                files[draft.block_id] = (
                    path.read_bytes().decode("utf-8") if path.is_file() else None
                )
            except UnicodeError:
                files[draft.block_id] = None
        build = state.research.builds[-1] if state.research.builds else None
        staleness = evaluate_staleness(state)
        return AuditInput(
            self.project.validate_config().venue,
            entry,
            state.issues.items,
            list(state.outer.drafts.values()),
            files,
            self._evidence(state),
            self._strict(state),
            build,
            bool(build and intact(self.project.workspace, build)),
            state.research.claims,
            response_only=state.research.workflow.response_only,
            lightweight_paper=bool(
                state.external_text or state.manuscript_changes.items
            )
            and not (
                state.tasks.items
                or build
                or self.project.validate_config().paths.main_tex
                or state.research.workflow.status != "new"
                and not (
                    state.strategies.items and state.research.workflow.response_only
                )
            ),
            workspace_findings=[
                Finding(
                    rule=item.reason,
                    level="FAIL",
                    target=item.entity_id,
                    message=f"Refresh this response after {item.source_id}.",
                )
                for item in staleness.items
                if item.entity_type == "response_block"
            ]
            + [
                Finding(
                    rule="gate_two_required",
                    level="FAIL",
                    target=eid,
                    message="Resolve the adverse result at Gate 2 before signing off.",
                )
                for eid in staleness.pending_decisions
            ],
        )

    def critique(self, record: CriticRecord, actor: str, reason: str) -> None:
        with self.project.session(write=True) as s:
            draft = s.outer.drafts[record.block_id]
            check_version(draft.version, record.version, draft.block_id)
            dispatch = s.dispatches.items.get(record.dispatch_id)
            if (
                not dispatch
                or dispatch.role != "critic"
                or dispatch.status != "succeeded"
                or latest(s).snapshot_id != record.snapshot_id
                or record.context_hash != review_basis(s, draft.block_id)
                or draft.approval_id
            ):
                raise invalid("critique", "Critic dispatch or target is not current")
            self.project.commit_outer(
                s,
                Change(operation="critique", critique=record),
                actor,
                reason,
                dry_run=False,
            )

    def audit(
        self,
        checker: Callable[[AuditInput], AuditReport],
        actor: str,
        reason: str,
        *,
        dry_run: bool = False,
        reuse: bool = False,
    ) -> AuditReport:
        with self.project.session(write=True, dry_run=dry_run) as state:
            report = checker(self.inputs(state))
            report.critic_reviews = list(state.outer.critiques)
            if reuse and state.outer.audit == report:
                return report
            changes = []
            for i in state.issues.items.values():
                if (
                    report.passed and i.status == "drafted" and i.response_block_id
                ) or (not report.passed and i.status == "audited"):
                    changes.append(
                        i.model_copy(
                            update={
                                "version": i.version + 1,
                                "status": IssueStatus.AUDITED
                                if report.passed
                                else IssueStatus.DRAFTED,
                            }
                        )
                    )
            self.project.commit_outer(
                state,
                Change(operation="audit", issues=changes, audit=report),
                actor,
                reason,
                dry_run=dry_run,
            )
            return report

    def preview(
        self, checker: Callable[[AuditInput], AuditReport], *, dry_run: bool = False
    ) -> dict[str, Any]:
        with self.project.session(dry_run=dry_run) as state:
            report = checker(self.inputs(state))
            if (
                not report.passed
                or not state.outer.audit
                or not state.outer.audit.passed
            ):
                raise StateError(
                    "audit_required",
                    "preview",
                    "No current passing audit",
                    "Fix findings and run rebuttal audit.",
                    4,
                )
            return {
                "mode": "local_human_review",
                "forum_id": latest(state).forum_id,
                "responses": [
                    {
                        "target": d.target_reviewer,
                        "text": d.text,
                        "version": d.version,
                        "issue_ids": d.issue_ids,
                    }
                    for d in state.outer.drafts.values()
                ],
            }
