"""Agent-facing capabilities. No caller-supplied identity or decision endpoints."""

from dataclasses import replace
from typing import Any, Literal

from pydantic import BaseModel

from rebuttalflow.controller.domain import Domain
from rebuttalflow.controller.issue_ctrl import Issues
from rebuttalflow.controller.plan import Proposal, propose_plan
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.responses import Responses
from rebuttalflow.controller.reviews import invalid
from rebuttalflow.controller.task_ctrl import Intent, Tasks
from rebuttalflow.models.adaptation import StrategyReevaluation, Trigger
from rebuttalflow.models.cluster import IssueCluster
from rebuttalflow.models.issue import TriageItem
from rebuttalflow.models.response import DraftInput
from rebuttalflow.models.strategy import ResponseStrategy
from rebuttalflow.models.task import TaskSpec
from rebuttalflow.outer_loop.drafting import export_issue
from rebuttalflow.outer_loop.linters import check
from rebuttalflow.outer_loop.paper import manuscript_diff, sync_manuscript


class AdaptationInput(StrategyReevaluation):
    # The Controller computes the current impact basis unless the agent pins it.
    impact_id: str = ""


class WorkspaceTools:
    def __init__(self, project: Project, dry_run: bool = False):
        self.p = project
        self.d = Domain(project)
        self.intent = Intent("agent:mcp", "Workspace proposal", dry_run)

    def project_status(self) -> object:
        """Project progress, stale counts and prioritized next actions."""
        return self.p.status(dry_run=self.intent.dry)

    def list_issues(
        self,
        reviewer: str | None = None,
        cluster: str | None = None,
        status: str | None = None,
        disposition: str | None = None,
        stale: bool | None = None,
    ) -> object:
        """Filter issues with immutable reviewer quotes and version pins."""
        return [
            export_issue(i)
            for i in Issues(self.p).list(
                reviewer=reviewer,
                cluster=cluster,
                status=status,
                disposition=disposition,
                stale=stale,
                dry_run=self.intent.dry,
            )
        ]

    def get_context(
        self,
        entity_type: Literal[
            "issue",
            "cluster",
            "strategy",
            "task",
            "evidence",
            "manuscript_change",
            "response",
        ],
        entity_id: str,
    ) -> object:
        """Read an entity alongside linked quotes, research, edits and peer responses."""
        with self.p.session(dry_run=self.intent.dry) as s:
            tables: dict[str, dict[str, Any]] = {
                "issue": s.issues.items,
                "cluster": s.clusters.items,
                "strategy": s.strategies.items,
                "task": s.tasks.items,
                "evidence": s.research.evidence,
                "manuscript_change": s.manuscript_changes.items,
                "response": s.outer.drafts,
            }
            entity = tables[entity_type].get(entity_id)
            if entity is None:
                raise invalid("entity_id", "Unknown entity")
            ids = set(
                [entity_id]
                if entity_type == "issue"
                else getattr(
                    entity, "issue_ids", getattr(entity, "linked_issue_ids", [])
                )
            )
            for c in s.clusters.items.values():
                if c.status == "confirmed" and ids.intersection(c.issue_ids):
                    ids.update(c.issue_ids)

            def related(items: dict[str, Any]) -> list[BaseModel]:
                return [v for v in items.values() if ids.intersection(v.issue_ids)]

            return {
                "entity": entity,
                "issues": [export_issue(s.get_issue(k)) for k in sorted(ids)],
                "strategies": related(s.strategies.items),
                "evidence": related(s.research.evidence),
                "manuscript_changes": related(s.manuscript_changes.items),
                "responses": related(s.outer.drafts),
            }

    def get_manuscript_status(self) -> object:
        """Tracked Git changes, registered edits and optional build label index."""
        with self.p.session(dry_run=self.intent.dry) as s:
            paper = (
                self.p.workspace.project_dir / self.p.validate_config().paths.paper_root
            )
            try:
                base, _, paths, _ = manuscript_diff(paper, "HEAD", None)
                diff: dict[str, Any] = {"base": base, "changed_paths": paths}
            except StateError as exc:
                diff = {"note": exc.reason, "changed_paths": []}
            return {
                "git": diff,
                "changes": s.manuscript_changes.items,
                "builds": s.research.builds,
            }

    def evaluate_impact(self, entity_type: Trigger, entity_id: str) -> object:
        """Find affected reviewers and draft conflicts from explicit bindings."""
        return self.d.impact(entity_type, entity_id, dry_run=self.intent.dry)

    def propose_plan(
        self,
        snapshot_id: str | None = None,
        issues: list[TriageItem] | None = None,
        clusters: list[IssueCluster] | None = None,
        strategies: list[ResponseStrategy] | None = None,
        tasks: list[TaskSpec] | None = None,
    ) -> object:
        """Atomically propose issues, clusters, strategies and optional unlocked tasks. Never confirms."""
        return propose_plan(
            self.p,
            Proposal(
                snapshot_id=snapshot_id,
                issues=issues or [],
                clusters=clusters or [],
                strategies=strategies or [],
                tasks=tasks or [],
            ),
            dry_run=self.intent.dry,
        )

    def record_external_result(
        self,
        path: str,
        issue_ids: list[str],
        environment_note: str | None = None,
        provenance_kind: Literal[
            "external_import", "manuscript_existing"
        ] = "external_import",
        claim_impacts: dict[
            str, Literal["supports", "weakens", "refutes", "inconclusive"]
        ]
        | None = None,
        evidence_id: str | None = None,
        expected_version: int = 0,
    ) -> object:
        """Import a project-relative CSV/JSON/Markdown result and preview cross-reviewer impact."""
        root = self.p.workspace.project_dir
        source = (root / path).resolve()
        if (
            not source.is_relative_to(root)
            or any(part.startswith(".") for part in source.relative_to(root).parts)
            or not source.is_file()
        ):
            raise invalid("path", "Select an ordinary result file inside the project")
        ev = self.d.record_external_result(
            source,
            issue_ids,
            self.intent.actor,
            environment_note,
            expected_version=expected_version,
            evidence_id=evidence_id,
            provenance_kind=provenance_kind,
            claim_impacts=claim_impacts,
            dry_run=self.intent.dry,
        )
        return {
            "evidence": ev,
            "impact": None
            if self.intent.dry
            else self.d.impact("evidence", ev.evidence_id),
        }

    def record_manuscript_change(
        self,
        change_id: str,
        summary: str,
        issue_ids: list[str],
        strategy_ids: list[str] | None = None,
        base: str | None = None,
        result: str | None = None,
        expected_version: int = 0,
    ) -> object:
        """Register a manual manuscript note or capture a tracked Git diff."""
        return sync_manuscript(
            self.p,
            change_id,
            summary,
            issue_ids,
            strategy_ids or [],
            base,
            result,
            expected_version,
            self.intent.actor,
            self.intent.reason,
            self.intent.dry,
        )

    def create_or_update_task(
        self, strategy_id: str, spec: TaskSpec, expected_version: int = 0
    ) -> object:
        """Create an unlocked shared task, edit its draft, or propose the next protocol revision."""
        tasks = Tasks(self.p)
        intent = replace(self.intent, strategy_id=strategy_id)
        if not expected_version:
            return tasks.create(spec.linked_issue_ids[0], spec, intent)
        old = tasks.get(spec.task_id, expected_version, dry=self.intent.dry)
        if (
            old.status == "draft"
            and spec.status == "draft"
            and spec.linked_issue_ids == old.linked_issue_ids
            and spec.protocol_version == old.protocol_version
            and not (spec.protocol_hash or spec.worktree_path)
        ):
            return tasks.change(old, "edit", intent, spec=spec)
        return tasks.revise(old, spec, intent)

    def propose_adaptation(
        self, proposal: AdaptationInput, expected_version: int = 0
    ) -> object:
        """Propose an evidence-bound strategy review. A human decides Gate 2."""
        return self.d.propose_adaptation(
            proposal.model_dump(exclude_unset=True),
            expected_version,
            self.intent.actor,
            self.intent.reason,
            dry_run=self.intent.dry,
        )

    def propose_response_update(
        self, draft: DraftInput, expected_version: int
    ) -> object:
        """Register a version-pinned reviewer reply; preserves previous text in the event log."""
        return Responses(self.p).register(
            draft,
            expected_version,
            self.intent.actor,
            self.intent.reason,
            dry_run=self.intent.dry,
        )

    def run_audit(self) -> object:
        """Read-only coverage, provenance, consistency, anonymity and length checks."""
        with self.p.session(dry_run=self.intent.dry) as s:
            report = check(Responses(self.p).inputs(s))
            return {
                "passed": report.passed,
                "findings": report.findings,
                "critic_reviews": s.outer.critiques,
            }
