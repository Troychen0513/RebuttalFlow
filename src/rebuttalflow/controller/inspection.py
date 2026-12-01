"""One read model for the local inspector, including read-only draft history."""

from difflib import unified_diff
from typing import Any

from rebuttalflow.controller.next_actions import compute_next_actions, proposed_versions
from rebuttalflow.controller.project import Project
from rebuttalflow.state.event_log import read_events
from rebuttalflow.state.staleness import evaluate_staleness


def inspect_project(project: Project) -> dict[str, Any]:
    with project.session() as s:
        history: dict[str, list[dict[str, Any]]] = {}
        recent = []
        for event in read_events(project.workspace.log):
            recent.append(
                {
                    "actor": event.actor,
                    "type": event.entity_type,
                    "operation": event.new_state,
                    "id": event.entity_id,
                }
            )
            if event.entity_type == "outer_loop" and event.new_state == "register":
                draft = event.payload.get("draft")
                if isinstance(draft, dict):
                    rows = history.setdefault(str(draft["block_id"]), [])
                    text = str(draft["text"])
                    delta = list(
                        unified_diff(
                            rows[-1]["text"].splitlines() if rows else [],
                            text.splitlines(),
                            fromfile="previous",
                            tofile="registered",
                            lineterm="",
                        )
                    )
                    rows.append(
                        {
                            "version": draft["version"],
                            "text": text,
                            "diff": "\n".join(delta),
                        }
                    )
        return {
            "project": s.project or project.seed(),
            "folder": project.workspace.project_dir.name,
            "revision": s.event_count,
            **compute_next_actions(s),
            "proposed": proposed_versions(s),
            "stale": evaluate_staleness(s).items,
            "issues": s.issues.items,
            "clusters": s.clusters.items,
            "strategies": s.strategies.items,
            "evidence": s.research.evidence,
            "tasks": s.tasks.items,
            "runs": s.runs.items,
            "changes": s.manuscript_changes.items,
            "diffs": s.diffs,
            "reevaluations": s.reevaluations.items,
            "drafts": s.outer.drafts,
            "tickets": s.approvals.items,
            "history": history,
            "events": recent[-8:][::-1],
            "audit": s.outer.audit,
            "forum": s.outer.reviews[-1].forum_id if s.outer.reviews else None,
        }
