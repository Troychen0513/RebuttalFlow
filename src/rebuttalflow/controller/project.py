import errno
import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from rebuttalflow.models.response import ResponseDraft
from rebuttalflow.models.review import FollowUp, ReviewSnapshot
from rebuttalflow.models.workspace import WorkspaceConfig
from rebuttalflow.state.atomic_io import sync_directory
from rebuttalflow.state.errors import StateError
from rebuttalflow.state.event_log import append_event, create_log
from rebuttalflow.state.locking import locked
from rebuttalflow.state.projection import Changes, Projection, StateEvent
from rebuttalflow.state.snapshot import materialize, replay
from rebuttalflow.state.workspace import Workspace, input_path


class Project:
    def __init__(self, root: Path, lock_timeout: float = 5):
        self.workspace = Workspace(root.resolve())
        self.lock_timeout = lock_timeout

    def config(self) -> WorkspaceConfig:
        ws = self.workspace
        if any(
            p.resolve() != p
            for p in (
                ws.root,
                ws.state,
                ws.log,
                ws.state / ".lock",
                ws.root / "config.yaml",
            )
        ):
            raise ValueError("Refusing symlinked workspace")
        return ws.config()

    def source(self, name: str) -> Path:
        return input_path(self.workspace.project_dir, name)

    def add_followup(
        self, reviewer: str, text: str, note_id: str | None = None
    ) -> FollowUp:
        digest = hashlib.sha256(text.encode()).hexdigest()
        key = note_id or hashlib.sha256(f"{reviewer}:{digest}".encode()).hexdigest()
        note = FollowUp(
            note_id=key,
            reviewer_id=reviewer,
            raw_text=text,
            note_hash=digest,
            added_at=datetime.now(UTC),
        )

        def add(s: Projection) -> Changes:
            if key in s.followups:
                old = s.followups[key]
                if (old.reviewer_id, old.note_hash) != (reviewer, digest):
                    raise ValueError(
                        "Follow-up ID already belongs to different content"
                    )
                return Changes()
            return Changes(followups={key: note})

        return self.transact("add_followup", add).followups[key]

    def init(
        self,
        config: WorkspaceConfig | None = None,
        review: ReviewSnapshot | None = None,
    ) -> None:
        ws = self.workspace
        if ws.root.exists():
            self.config()
            raise StateError(
                "already_initialized",
                str(ws.root),
                "Workspace already exists",
                "init never overwrites it.",
            )
        cfg = config or WorkspaceConfig(project_name=ws.project_dir.name)
        if cfg.frozen_pdf_path:
            path = self.source(cfg.frozen_pdf_path)
            if path.suffix.lower() != ".pdf":
                raise ValueError("Expected a frozen PDF")
            cfg = cfg.model_copy(
                update={"frozen_pdf_path": str(path.relative_to(ws.project_dir))}
            )
        # Publish the whole initialized workspace, never a half-written config or log.
        with TemporaryDirectory(dir=ws.project_dir, prefix=".rf-init-") as tmp:
            staged = Project(Path(tmp))
            staging = staged.workspace
            staging.scaffold(cfg)
            with locked(staging.state / ".lock", self.lock_timeout):
                create_log(staging.log)
                staged._commit(Projection(), "init", Changes(review=review))
            try:
                staging.root.rename(ws.root)
            except OSError as exc:
                if exc.errno not in (errno.EEXIST, errno.ENOTEMPTY):
                    raise
                raise StateError(
                    "already_initialized",
                    str(ws.root),
                    "Workspace already exists",
                    "init never overwrites it.",
                ) from exc
            sync_directory(ws.project_dir)

    def _commit(self, state: Projection, action: str, changes: Changes) -> None:
        event = StateEvent(
            event_id=uuid4().hex,
            sequence=state.event_count + 1,
            action=action,
            at=datetime.now(UTC),
            changes=changes,
        )
        state.apply(event)
        append_event(self.workspace.log, event)
        materialize(self.workspace, state)

    def transact(
        self, action: str, update: Callable[[Projection], Changes]
    ) -> Projection:
        self.config()
        with locked(self.workspace.state / ".lock", self.lock_timeout):
            state = replay(self.workspace)
            delta = update(state.model_copy(deep=True))
            if delta != Changes():
                self._commit(state, action, delta)
            return state

    def read(self) -> Projection:
        self.config()
        with locked(self.workspace.state / ".lock", self.lock_timeout):
            return replay(self.workspace)

    def rebuild(self) -> Projection:
        self.config()
        with locked(self.workspace.state / ".lock", self.lock_timeout):
            state = replay(self.workspace)
            materialize(self.workspace, state)
            return state

    def draft_history(self, target: str) -> list[ResponseDraft]:
        """Collect saved replies for one target while validating the event history."""
        self.config()
        drafts: list[ResponseDraft] = []

        def capture(event: StateEvent) -> None:
            if draft := event.changes.drafts.get(target):
                drafts.append(draft)

        with locked(self.workspace.state / ".lock", self.lock_timeout):
            replay(self.workspace, on_event=capture)
        if not drafts:
            raise ValueError(f"Unknown draft target: {target}")
        return drafts


__all__ = ["Changes", "Project", "Projection", "StateError"]
