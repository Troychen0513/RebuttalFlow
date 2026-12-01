from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import JsonValue, TypeAdapter, ValidationError

from rebuttalflow.controller.project import Project
from rebuttalflow.models.events import StateEvent
from rebuttalflow.models.issue import Issue, IssueStatus, IssueType
from rebuttalflow.state.errors import StateError, invalid_schema
from rebuttalflow.state.event_log import append_event
from rebuttalflow.state.outer import VersionedIssue
from rebuttalflow.state.snapshot import Projection, write_snapshot
from rebuttalflow.state.staleness import evaluate_staleness


class Issues:
    def __init__(self, project: Project):
        self.project = project

    def _commit(
        self,
        state: Projection,
        *,
        issue_id: str,
        action: Literal["create", "state_transition"],
        old_state: str | None,
        new_state: str,
        actor: str,
        reason: str,
        payload: dict[str, JsonValue],
        dry_run: bool,
    ) -> VersionedIssue:
        try:
            event = StateEvent(
                event_id=f"evt_{uuid4().hex}",
                timestamp=datetime.now(UTC),
                entity_type="issue",
                entity_id=issue_id,
                action=action,
                old_state=old_state,
                new_state=new_state,
                actor=actor,
                reason=reason,
                payload=payload,
            )
        except ValidationError as exc:
            raise invalid_schema(exc, "event") from exc
        result = state.apply(event)
        if not dry_run:
            ws = self.project.workspace
            append_event(ws.log, event)
            write_snapshot(ws.state / "issues.json", state.issues)
        return result

    def create(
        self,
        data: Mapping[str, object],
        *,
        actor: str,
        reason: str,
        dry_run: bool = False,
    ) -> VersionedIssue:
        with self.project.session(write=True, dry_run=dry_run) as state:
            try:
                issue = Issue.model_validate(data)
            except ValidationError as exc:
                raise invalid_schema(exc, "issue.create") from exc
            return self._commit(
                state,
                issue_id=issue.id,
                action="create",
                actor=actor,
                reason=reason,
                old_state=None,
                new_state="new",
                payload=issue.model_dump(mode="json"),
                dry_run=dry_run,
            )

    def transition(
        self,
        issue_id: str,
        to: str,
        *,
        expected_version: int,
        actor: str,
        reason: str,
        dry_run: bool = False,
    ) -> VersionedIssue:
        with self.project.session(write=True, dry_run=dry_run) as state:
            old = state.get_issue(issue_id)
            if to == "audited" or (old.route and to == "drafted"):
                raise StateError(
                    "workflow_required",
                    "issue.status",
                    "Manual transition bypasses the draft/audit gate",
                    "Use draft generate to register content and draft audit to check it.",
                    3,
                )
            return self._commit(
                state,
                issue_id=issue_id,
                action="state_transition",
                actor=actor,
                reason=reason,
                old_state=old.status,
                new_state=to,
                payload={"expected_version": expected_version},
                dry_run=dry_run,
            )

    def show(self, issue_id: str, *, dry_run: bool = False) -> VersionedIssue:
        with self.project.session(dry_run=dry_run) as state:
            return state.get_issue(issue_id)

    def list(
        self,
        *,
        status: str | None = None,
        issue_type: str | None = None,
        cluster: str | None = None,
        reviewer: str | None = None,
        disposition: str | None = None,
        stale: bool | None = None,
        dry_run: bool = False,
    ) -> list[VersionedIssue]:
        try:
            if status is not None:
                TypeAdapter(IssueStatus).validate_python(status)
            if issue_type is not None:
                TypeAdapter(IssueType).validate_python(issue_type)
        except ValidationError as exc:
            raise invalid_schema(exc, "issue.list.filter") from exc
        with self.project.session(dry_run=dry_run) as state:
            behind = (
                {
                    i.entity_id
                    for i in evaluate_staleness(state).items
                    if i.entity_type == "issue"
                }
                if stale is not None
                else set()
            )
            return [
                i
                for i in sorted(state.issues.items.values(), key=lambda i: i.id)
                if (status is None or i.status == status)
                and (issue_type is None or i.type == issue_type)
                and (cluster is None or cluster in {i.cluster, i.cluster_id})
                and (disposition is None or disposition == i.disposition)
                and (stale is None or (i.id in behind) == stale)
                and (reviewer is None or i.review_id == reviewer)
            ]
