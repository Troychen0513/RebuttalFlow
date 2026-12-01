import json

from rebuttalflow.controller.experiment_files import write
from rebuttalflow.controller.next_actions import compute_next_actions
from rebuttalflow.controller.project import Project


def morning_digest(project: Project, *, dry: bool = False) -> dict[str, object]:
    with project.session(dry_run=dry) as s:
        limit = project.validate_config().resources.max_gpu_hours
        hours = sum(r.gpu_hours for r in s.runs.items.values())
        tasks = {k: t.status.value for k, t in s.tasks.items.items()}
        runs = {k: r.status.value for k, r in s.runs.items.items()}
        notices = [
            f"{r.run_id}: {n}"
            for r in s.runs.items.values()
            for n in [*r.notices, *([r.failure_reason] if r.failure_reason else [])]
        ]
        result: dict[str, object] = {
            **(progress := compute_next_actions(s)),
            "reviewers": (
                reviewers := {
                    r: {
                        i.id: i.status.value
                        for i in s.issues.items.values()
                        if i.review_id == r
                    }
                    for r in sorted({i.review_id for i in s.issues.items.values()})
                }
            ),
            "tasks": tasks,
            "runs": runs,
            "gpu_hours": hours,
            "budget_gpu_hours": limit,
            "remaining_gpu_hours": limit - hours,
            "notices": notices,
        }
        if not dry:
            lines = [
                "# Morning digest",
                f"GPU-hours: {hours:.6f} used / {limit:g} budget",
                "## Tasks",
                *(f"- {k}: {v}" for k, v in tasks.items()),
                "## Runs",
                *(f"- {k}: {v}" for k, v in runs.items()),
                "## Notices",
                *(f"- {n}" for n in notices),
                "## Reviewer progress",
                *(
                    f"- {r}: " + ", ".join(f"{k} ({v})" for k, v in issues.items())
                    for r, issues in reviewers.items()
                ),
                "## Next actions",
                *(
                    f"- {a['priority']} / {a['target']}: {a['label']} | {a['command']}"
                    for a in progress["next_actions"]
                ),
            ]
            write(
                project.workspace, "reports/morning_digest.md", "\n".join(lines) + "\n"
            )
            write(
                project.workspace,
                "reports/morning_digest.json",
                json.dumps(result, indent=2) + "\n",
            )
        return result
