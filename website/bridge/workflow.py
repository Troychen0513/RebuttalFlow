"""Loopback UI adapter for the core's snapshot-pinned, design-only author workflow."""

import secrets
import threading
from contextlib import contextmanager
from pathlib import Path

from rebuttalflow.cli.publish_cmd import dry_submission
from rebuttalflow.controller.approval_ctrl import Approvals
from rebuttalflow.controller.author_routes import reviewed_routes
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.reviews import Reviews
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.controller.workflow_ctrl import WorkflowControl
from rebuttalflow.models.config import PROPOSAL_LABELS, ProposalAgent
from rebuttalflow.orchestrator.review_flow import review_block
from rebuttalflow.orchestrator.workflow import WorkflowRunner
from rebuttalflow.outer_loop.drafting.author_review import official_context
from rebuttalflow.outer_loop.ingestion import OpenReviewReadOnlyClient, fetch
from rebuttalflow.outer_loop.ingestion.author import API, forum_id
from rebuttalflow.outer_loop.linters import check, preview


class Denied(ValueError):
    """Only fixed, non-sensitive messages may cross the HTTP boundary."""


class Reader(OpenReviewReadOnlyClient):
    name = "openreview-author-v2"

    def __init__(self, email, password, invitation=None):
        super().__init__(API, invitation)
        self.email, self.password = email, password
        self.token = ""

    @contextmanager
    def _session(self):
        # Use the SDK's read session, never its interactive login / MFA prompt.
        with self._client().session as session:
            session.trust_env = False
            with session.post(
                API + "/login",
                json={"id": self.email, "password": self.password, "expiresIn": 600},
                timeout=(5, 30),
                allow_redirects=False,
            ) as response:
                if response.status_code != 200:
                    raise StateError(
                        "author_login_declined",
                        "openreview",
                        "Login declined",
                        "Check your account in the personal terminal.",
                        5,
                    )
                token = response.json().get("token")
                if not isinstance(token, str) or not token:
                    raise StateError(
                        "interactive_login_required",
                        "openreview",
                        "Interactive login required",
                        "Use the personal terminal CLI for MFA.",
                        5,
                    )
                self.token = token
                session.headers["Authorization"] = "Bearer " + token
            try:
                yield session
            finally:
                session.headers.pop("Authorization", None)

    def fetch(self, fid):
        data = super().fetch(fid)

        # Fail closed if private login material is echoed in any archived field.
        def strings(value):
            if isinstance(value, str):
                yield value
            elif isinstance(value, dict):
                for k, v in value.items():
                    yield k
                    yield from strings(v)
            elif isinstance(value, list):
                for v in value:
                    yield from strings(v)

        secrets_in_request = [s for s in (self.email, self.password, self.token) if s]
        if any(
            secret in value
            for value in strings(data.model_dump(mode="json"))
            for secret in secrets_in_request
        ):
            raise Denied("Snapshot contains login material; nothing was archived.")
        return data

    def close(self):
        self.email = self.password = self.token = ""


class Session:
    def __init__(self, root: Path, forum: str, *, adapter: ProposalAgent):
        self.root = root
        self.forum = forum_id(forum)
        self.adapter = adapter
        self.agent_label = PROPOSAL_LABELS[adapter]
        self.project = Project(root)
        self.project.init(forum_id=self.forum)
        self.flow = WorkflowRunner(
            self.project, Intent("controller", "Local author studio; design only")
        )
        self.flow.ctrl.checkpoint(
            author_forum=self.forum, author_adapter=adapter, response_only=True
        )
        self.lock = threading.Lock()
        self.snapshot = ""
        self.routes = None
        self.tickets = []
        self.receipts = []
        self.update("sync", 0, {})

    def update(self, action, node, material):
        self.view = {
            "next": action,
            "node": node,
            "material": material,
            "revision": secrets.token_urlsafe(16),
            "workspace": str(self.root),
            "agent": self.agent_label,
        }
        return self.view

    def sync(self, body):
        if self.view["next"] != "sync" or forum_id(body["forum_url"]) != self.forum:
            raise Denied("Start a new session for another snapshot.")
        email, password = body.pop("email", ""), body.pop("password", "")
        if not all(
            isinstance(s, str) and s and len(s) <= 2048 for s in (email, password)
        ):
            raise Denied("Email and password are required.")
        source = Reader(email, password, body.get("review_invitation") or None)
        del email, password
        try:
            fetch(
                self.project, source, forum_id=self.forum, reason="Read-only local sync"
            )
        finally:
            source.close()
        bundle = official_context(self.project)
        self.snapshot = bundle["snapshot_id"]
        return self.update(
            "triage",
            1,
            {
                "reviews": {n["alias"]: n["fields"] for n in bundle["official"]},
                "max_worker_dispatches": 1 + 4 * len(bundle["official"]),
                "experiments": "design only",
            },
        )

    def step(self, body):
        action = body.get("action")
        if (
            action != self.view["next"]
            or body.get("revision") != self.view["revision"]
            or body.get("confirm") is not True
        ):
            raise Denied("Stale or unconfirmed action.")
        p, f = self.project, self.flow
        actor = "human:local-studio"
        if action == "triage":
            with f.ctrl.exclusive():
                bundle = official_context(p)
                fields = {n["alias"]: n["fields"] for n in bundle["official"]}
                if (
                    bundle["snapshot_id"] != self.snapshot
                    or fields != self.view["material"]["reviews"]
                    or f.ctrl.view().research.workflow.author_adapter != self.adapter
                ):
                    raise Denied(
                        "The review material or agent changed. Start a new session."
                    )
                WorkflowControl(
                    p,
                    Intent(
                        actor,
                        f"Authorized external {self.agent_label} for the displayed review fields",
                    ),
                ).checkpoint(author_snapshot=self.snapshot)
            try:
                f.execute(author_snapshot=self.snapshot, response_only=True)
            except StateError as e:
                if (
                    e.exit_code != 5
                    or f.ctrl.view().research.workflow.stage != "confirm"
                ):
                    raise
            records = [
                {
                    "id": i.id,
                    "version": i.version,
                    "quote": i.original_quote,
                    "strategy": i.response_strategy,
                }
                for i in f.ctrl.view().issues.items.values()
                if i.status == "triaged" and not i.human_confirmed
            ]
            if not records:
                raise Denied("No pending triage proposals.")
            return self.update("confirm_issues", 2, {"issues": records})
        if action == "confirm_issues":
            records = self.view["material"]["issues"]
            if sorted(body.get("issues", [])) != sorted(i["id"] for i in records):
                raise Denied("Review and confirm every proposed issue.")
            for i in records:
                Reviews(p).confirm(
                    i["id"],
                    i["version"],
                    actor,
                    "Reviewed the displayed quote and proposed design",
                )
            return self.update(
                "plan_and_run", 3, {"experiments_run": 0, "mode": "design only"}
            )
        if action == "plan_and_run":
            f.execute(resume=True, author_snapshot=self.snapshot)
            return self.update(
                "review_drafts",
                5,
                {b: d.text for b, d in f.ctrl.view().outer.drafts.items()},
            )
        if action == "review_drafts":
            reports = {}
            for block in f.ctrl.view().outer.drafts:
                reports[block] = review_block(p, block, 1, 2, f.intent)
                if reports[block]["verdict"] != "accept":
                    return self.update("blocked", 5, reports)
            return self.update("audit", 6, reports)
        if action == "audit":
            material = preview(p)
            self.routes = reviewed_routes(p, self.snapshot)
            if self.routes:
                limit, targets = self.routes
                return self.update(
                    "confirm_routes",
                    7,
                    {
                        "character_limit": limit,
                        "targets": {k: v.model_dump() for k, v in targets.items()},
                        "preview": material,
                    },
                )
            return self.prepare()
        if action == "confirm_routes":
            reviewed_routes(p, self.snapshot, accepted=self.routes)
            return self.prepare()
        if action == "approve_dry_run":
            block, reviewed = self.tickets[0]
            aid = (
                Approvals(p, check)
                .create(
                    block,
                    actor,
                    "Reviewed exact payload for local dry-run",
                    60,
                    reviewed=reviewed,
                )
                .approval_id
            )
            self.receipts.append(dry_submission(p, aid))
            self.tickets.pop(0)
            return self.ticket_view()
        raise Denied("Unknown action.")

    def prepare(self):
        ctrl = Approvals(self.project, check)
        self.tickets = [
            (
                block,
                ctrl.create(
                    block,
                    "human:local-studio",
                    "Inspect exact dry-run payload",
                    60,
                    dry_run=True,
                ),
            )
            for block in self.flow.ctrl.view().outer.drafts
        ]
        return self.ticket_view()

    def ticket_view(self):
        if not self.tickets:
            return self.update(
                "done",
                7,
                {"submissions": self.receipts, "experiments_run": 0, "posted": 0},
            )
        _, t = self.tickets[0]
        return self.update(
            "approve_dry_run",
            7,
            {
                "content_hash": t.content_hash,
                "pdf_hash": t.pdf_hash,
                "payload": t.payload.model_dump(),
            },
        )
