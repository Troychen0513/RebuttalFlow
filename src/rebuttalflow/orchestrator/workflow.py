"""Resume by reconciling durable domain facts, not by replaying side effects."""

from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from typing import Any

from rebuttalflow.controller.domain import Domain
from rebuttalflow.controller.evidence_ctrl import EvidenceController, current
from rebuttalflow.controller.next_actions import compute_next_actions
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.responses import Responses
from rebuttalflow.controller.reviews import Reviews, check_version
from rebuttalflow.controller.task_ctrl import Intent, Tasks, problem
from rebuttalflow.controller.workflow_ctrl import WorkflowControl
from rebuttalflow.inner_loop.evidence import assess
from rebuttalflow.models.issue import TriageProposal
from rebuttalflow.models.response import DraftInput
from rebuttalflow.models.workflow import Workflow
from rebuttalflow.orchestrator.proposals import pending, proposal
from rebuttalflow.orchestrator.task_flow import TaskFlow
from rebuttalflow.outer_loop.drafting import context, show_review
from rebuttalflow.outer_loop.ingestion import (
    LocalJsonReviewSource,
    OpenReviewReadOnlyClient,
    fetch,
)
from rebuttalflow.outer_loop.linters import audit, preview
from rebuttalflow.outer_loop.paper import LatexCompiler, compile_paper


class WorkflowRunner:
    def __init__(
        self, project: Project, intent: Intent, *, compiler: LatexCompiler | None = None
    ):
        self.p = project
        self.intent = intent
        self.ctrl = WorkflowControl(project, intent)
        self.compiler = compiler

    def pause(self, stage: str, message: str, code: int = 5) -> None:
        self.ctrl.checkpoint(
            stage=stage,
            status="paused" if code == 5 else "blocked",
            next_action=message,
        )
        if code == 5:
            raise pending(message)
        raise problem(stage, message, code)

    def execute(
        self,
        *,
        local: Path | None = None,
        resume: bool = False,
        expected_version: int | None = None,
        with_repair: bool = False,
        response_only: bool = False,
        author_snapshot: str | None = None,
    ) -> dict[str, Any]:
        def check_request(wf: Workflow) -> None:
            if wf.author_forum and (
                not author_snapshot or wf.author_snapshot != author_snapshot
            ):
                raise problem(
                    "workflow",
                    "Resume this private, design-only project with its original review command and forum.",
                    5,
                )
            if expected_version is not None:
                check_version(wf.version, expected_version, "workflow")
            if resume and wf.status == "new":
                raise problem("workflow", "Start the workflow with workflow run", 3)
            if wf.status != "new" and response_only and not wf.response_only:
                raise problem(
                    "workflow",
                    "Cannot change the paper mode of an existing workflow",
                    3,
                )
            if (
                wf.status != "new"
                and local
                and str(local.resolve()) != wf.local_reviews
            ):
                raise problem(
                    "workflow", "Cannot change the source of an existing workflow", 3
                )

        if self.intent.dry:
            w = self.ctrl.view().research.workflow
            check_request(w)
            return {
                "dry_run": True,
                "response_only": response_only
                if w.status == "new"
                else w.response_only,
                "checkpoint": w.model_dump(),
                "next_action": w.next_action
                or "Ingest reviews; no subprocess or network access",
            }
        # Recover committed projections before resuming an interrupted handoff.
        with self.p.session(write=resume) as initial:
            if (
                initial.strategies.items
                and not self.p.validate_config().paths.main_tex
                and initial.research.workflow.status == "new"
            ):
                response_only = True
        with self.ctrl.exclusive():
            wf = self.ctrl.view().research.workflow
            check_request(wf)
            if wf.status == "new":
                wf = self.ctrl.checkpoint(
                    status="running",
                    with_repair=with_repair,
                    response_only=response_only,
                    local_reviews=str(local.resolve()) if local else None,
                    next_action="Ingest reviews",
                )
            try:
                if wf.stage == "ingestion":
                    self.ingest(wf)
                return self.advance()
            except StateError as exc:
                w = self.ctrl.view().research.workflow
                action = (
                    f"{exc.reason}. {exc.suggestion}"
                    if w.stage == "ingestion" and exc.path != "workflow"
                    else exc.reason
                )
                self.ctrl.checkpoint(
                    status="paused" if exc.exit_code == 5 else "blocked",
                    next_action=action,
                )
                raise

    def ingest(self, wf: Workflow) -> None:
        if wf.local_reviews:
            fetch(
                self.p,
                LocalJsonReviewSource(Path(wf.local_reviews)),
                actor=self.intent.actor,
                reason=self.intent.reason,
            )
        elif not self.ctrl.view().outer.reviews:
            cfg = self.p.validate_config()
            if not cfg.openreview.forum_id:
                self.pause(
                    "ingestion",
                    "Run review sync FORUM_URL or configure openreview.forum_id.",
                )
            fetch(
                self.p,
                OpenReviewReadOnlyClient(str(cfg.openreview.api_base)),
                actor=self.intent.actor,
                reason=self.intent.reason,
            )
        if not self.ctrl.view().outer.reviews[-1].reviewers:
            self.pause(
                "ingestion",
                "No official reviews in the current snapshot. Check author visibility "
                "and the review invitation, refresh the source, then resume.",
            )
        self.ctrl.checkpoint(
            stage="triage", status="running", next_action="Check current review anchors"
        )

    def advance(self) -> dict[str, Any]:
        s = self.ctrl.view()
        entry = s.outer.reviews[-1]
        issues = [i for i in s.issues.items.values() if i.status != "rejected"]
        if not issues or set(entry.reviewers) - {
            i.source_note_id
            for i in issues
            if i.source_hash == entry.note_hashes.get(i.source_note_id)
        }:
            bundle: dict[str, Any] = (
                {"snapshot_id": entry.snapshot_id}
                if s.research.workflow.author_forum
                else show_review(self.p, None)
            )
            bundle["reviewers"] = entry.reviewers
            triage = proposal(
                self.ctrl, "triage", "triage:" + entry.snapshot_id, bundle
            )
            assert isinstance(triage, TriageProposal)
            if set(entry.reviewers) - {
                i.source_note_id for i in [*issues, *triage.issues]
            }:
                self.pause(
                    "triage",
                    "Triage proposal omits a reviewer. Register a complete reviewed proposal with issue triage.",
                )
            Reviews(self.p).triage(triage, self.intent.actor, self.intent.reason)
            issues = [
                i
                for i in self.ctrl.view().issues.items.values()
                if i.status != "rejected"
            ]
        missing = [
            i.id
            for i in issues
            if not i.human_confirmed
            or i.source_hash != entry.note_hashes.get(i.source_note_id)
        ]
        if missing:
            self.pause(
                "confirm", "Review and run issue confirm for: " + ", ".join(missing)
            )
        s = self.ctrl.view()
        progress = compute_next_actions(s)
        for action in progress["next_actions"]:
            if action["priority"] == "gate_required":
                self.pause(
                    "confirm" if action["target"] == "plan" else "evidence",
                    action["label"] + ": " + action["command"],
                )
        groups: dict[str, list[str]] = defaultdict(list)
        if not s.research.workflow.author_forum:
            for sid, route in progress["strategy_routes"].items():
                strategy = s.strategies.items[sid]
                if route in {"disposition", "manuscript", "external_result"}:
                    action = next(
                        a
                        for a in progress["next_actions"]
                        if a["target"] == sid and a["priority"] == "executable"
                    )
                    self.pause("planning", action["label"] + ": " + action["command"])
                if (
                    route == "local_task"
                    or strategy.strategy_type in {"analysis", "experiment", "mixed"}
                    and any(
                        t.task_id in strategy.linked_task_ids
                        or set(strategy.issue_ids) <= set(t.linked_issue_ids)
                        for t in s.tasks.items.values()
                    )
                ):
                    groups["strategy:" + sid] = list(strategy.issue_ids)
        for i in issues:
            if (
                not i.active_strategy_id
                and i.route == "empirical"
                and not s.research.workflow.author_forum
            ):
                groups[i.cluster or i.id].append(i.id)
        task_ids: list[str] = []
        for keys in groups.values():
            s = self.ctrl.view()
            shared = [
                t
                for t in s.tasks.items.values()
                if set(keys) <= set(t.linked_issue_ids)
            ]
            if not shared:
                task = Tasks(self.p).create(keys[0], None, self.intent, linked=keys)
                shared = [task]
            task_ids.extend(t.task_id for t in shared)
        for key in dict.fromkeys(task_ids):
            self.experiment(key)
        s = self.ctrl.view()
        if s.strategies.items:
            progress = compute_next_actions(s)
            if progress["pending_decisions"]:
                self.pause(
                    "evidence",
                    "Gate 2: review " + ", ".join(progress["pending_decisions"]),
                )
            stale = Domain(self.p).stale()
            behind = [
                i.entity_id for i in stale.items if i.entity_type == "response_block"
            ]
            if behind:
                self.pause(
                    "draft",
                    "Refresh linked replies with draft generate: "
                    + ", ".join(sorted(set(behind))),
                )
        if not s.research.builds and not s.research.workflow.response_only:
            if not self.p.validate_config().paths.main_tex:
                self.pause(
                    "paper",
                    "Configure paths.paper_root and paths.main_tex, then commit the paper sources.",
                )
            self.ctrl.checkpoint(
                stage="paper",
                status="running",
                next_action="Compile committed paper sources",
            )
            compile_paper(self.p, self.intent, compiler=self.compiler)
        s = self.ctrl.view()
        build = s.research.builds[-1] if s.research.builds else None
        if build and (not build.succeeded or build.diagnostics):
            self.pause("paper", "Fix compile.log diagnostics and run paper compile.", 4)
        remaining = [i.id for i in issues if not s.issues.items[i.id].response_block_id]
        while remaining:
            bundle = context(self.p)
            bundle["unanswered_issue_ids"] = remaining
            draft = proposal(
                self.ctrl,
                "author",
                "author:"
                + entry.snapshot_id
                + ":"
                + (build.build_id if build else "response-only")
                + ":"
                + sha256("\0".join(sorted(remaining)).encode()).hexdigest()[:16],
                bundle,
            )
            assert isinstance(draft, DraftInput)
            if not set(draft.issue_ids).intersection(remaining):
                self.pause(
                    "draft",
                    "Author proposal did not cover an unanswered issue. Register a corrected response block.",
                )
            old = s.outer.drafts.get(draft.block_id)
            Responses(self.p).register(
                draft, old.version if old else 0, self.intent.actor, self.intent.reason
            )
            s = self.ctrl.view()
            remaining = [
                i.id for i in issues if not s.issues.items[i.id].response_block_id
            ]
        s = self.ctrl.view()
        if s.research.workflow.author_forum:
            return {"next_action": "Independent Critic review of registered drafts"}
        report = audit(
            self.p, actor=self.intent.actor, reason=self.intent.reason, reuse=True
        )
        if not report.passed:
            self.pause(
                "audit",
                "Inspect audits/audit_report.md; correct and re-register drafts or rebuild the paper.",
                4,
            )
        result = preview(self.p)
        self.ctrl.checkpoint(
            stage="preview",
            status="complete",
            next_action="Review the local preview. Editorial review and human publication approval are separate commands.",
        )
        return result

    def experiment(self, key: str) -> None:
        flow = TaskFlow(self.p)
        t = flow.tasks.get(key)
        if t.status in {"draft", "validated"}:
            self.pause(
                "planning",
                f"Edit tasks/{key}/task_spec.yaml, validate and run task approve {key} --expected-version {t.version} as a named human.",
            )
        if t.status == "protocol_locked":
            tree = flow.tree(t)
            dispatched = any(
                d.role == "coding"
                and d.target_entity_id == key
                and d.working_dir == str(tree.path)
                and d.status == "succeeded"
                for d in self.ctrl.view().dispatches.items.values()
            )
            if not dispatched:
                wf = self.ctrl.view().research.workflow
                reservation = f"coding:{key}:v{t.protocol_version}"
                if reservation in wf.handoffs:
                    self.pause(
                        "coding",
                        f"Interrupted coding dispatch for {key}. Inspect the worktree and finish a reviewed task dispatch before resuming; no worker was relaunched.",
                    )
                self.ctrl.checkpoint(
                    stage="coding",
                    status="running",
                    handoffs={**wf.handoffs, reservation: str(tree.path)},
                    next_action="Dispatch coding for " + key,
                )
                d = flow.dispatch(t, self.intent)
                if isinstance(d, dict) or d.status != "succeeded":
                    self.pause("coding", "Inspect blocked coding dispatch for " + key)
                t = flow.tasks.get(key)
            if not (tree.path / t.code.entrypoint).is_file():
                self.pause(
                    "coding",
                    f"Implement {t.code.entrypoint} in the handed-off worktree {tree.path}.",
                )
        if t.status in {"protocol_locked", "queued"}:
            self.ctrl.checkpoint(
                stage="experiment", status="running", next_action="Execute " + key
            )
            flow.run(
                t,
                self.intent,
                with_repair=self.ctrl.view().research.workflow.with_repair,
            )
            t = flow.tasks.get(key)
        attempts = [
            r
            for r in self.ctrl.view().runs.items.values()
            if r.task_id == key and r.protocol_hash == t.protocol_hash
        ]
        if not attempts or not all(r.finished_at for r in attempts):
            self.pause(
                "experiment",
                f"Task {key} is {t.status}; inspect archived attempts. No automatic duplicate run.",
            )
        ctrl = EvidenceController(self.p)
        e = ctrl.validate(key, assess, self.intent)
        if e.validation_status != "validated":
            if compute_next_actions(self.ctrl.view())["pending_decisions"]:
                self.pause(
                    "evidence",
                    f"Gate 2: inconclusive result {e.evidence_id}; propose an adaptation.",
                )
            self.pause(
                "evidence",
                f"{e.evidence_id} rejected: inspect validation_report before revising the protocol.",
                4,
            )
        s = self.ctrl.view()
        if all(
            s.get_issue(i).active_strategy_id for i in t.linked_issue_ids
        ) and current(self.p.workspace, s, e):
            # Integrity allows drafting, not an unverified scientific assertion.
            # The claim/verification checks still apply when the draft cites a claim.
            return
        if not e.human_verified:
            self.pause(
                "evidence",
                f"Inspect and run evidence verify {e.evidence_id} --expected-version {e.version}.",
            )
        s = self.ctrl.view()
        if not current(self.p.workspace, s, e) or not any(
            c.confirmed_by
            and e.evidence_id
            in c.supporting_evidence_ids + c.contradicting_evidence_ids
            for c in s.research.claims.values()
        ):
            self.pause(
                "claims",
                f"Register and human-confirm a supporting or contradicting claim mapping for {e.evidence_id}.",
            )
