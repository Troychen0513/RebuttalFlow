import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pydantic_core import to_jsonable_python

from rebuttalflow.controller.artifacts import workspace_file
from rebuttalflow.controller.experiment_files import write
from rebuttalflow.controller.project import Project
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.models.dispatch import AgentDispatchRecord
from rebuttalflow.models.workflow import Workflow
from rebuttalflow.state.locking import locked
from rebuttalflow.state.research import ResearchChange
from rebuttalflow.state.snapshot import Projection


class WorkflowControl:
    def __init__(self, project: Project, intent: Intent):
        self.project = project
        self.intent = intent

    @contextmanager
    def exclusive(self) -> Iterator[None]:
        with locked(workspace_file(self.project.workspace, "state/workflow.lock"), 0):
            yield

    def view(self) -> Projection:
        with self.project.session(dry_run=self.intent.dry) as s:
            return s

    def checkpoint(self, **updates: object) -> Workflow:
        with self.project.session(write=True, dry_run=self.intent.dry) as s:
            old = s.research.workflow
            new = Workflow.model_validate({**old.model_dump(), **updates})
            if new == old:
                return old
            new.version += 1
            self.project.research(
                s,
                ResearchChange(operation="checkpoint", workflow=new),
                self.intent.actor,
                self.intent.reason,
                dry_run=self.intent.dry,
            )
            return new

    def bundle(self, did: str, context: dict[str, object]) -> Path:
        root = workspace_file(self.project.workspace, "dispatches/" + did)
        (root / "work").mkdir(parents=True, exist_ok=False)
        write(
            self.project.workspace,
            f"dispatches/{did}/context.json",
            json.dumps(to_jsonable_python(context), ensure_ascii=False, indent=2)
            + "\n",
        )
        return root

    def dispatch(self, d: AgentDispatchRecord) -> None:
        with self.project.session(write=True) as s:
            self.project.research(
                s,
                ResearchChange(operation="handoff", dispatch=d),
                self.intent.actor,
                self.intent.reason,
            )
