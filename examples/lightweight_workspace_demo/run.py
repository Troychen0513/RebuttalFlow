"""Create a new, entirely synthetic v0.3 workspace for local browser review."""

import argparse
import json
from pathlib import Path

from rebuttalflow.controller.project import Project
from rebuttalflow.models.issue import Issue
from rebuttalflow.models.workspace import WorkspaceConfig
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.drafting.export import export_replies
from rebuttalflow.outer_loop.ingestion.text import import_reviews


def create(root: Path) -> None:
    root.mkdir(exist_ok=True)
    if any(root.iterdir()):
        raise ValueError("Demo requires an empty directory")
    reviews = root / "reviews.md"
    reviews.write_text(
        "# R1\nRating: 5\nConfidence: 4\nDoes retrieval help on the long-context split?\n# R3\nRating: 6\nConfidence: 3\nPlease compare against a matched baseline.\n"
    )
    p = Project(root)
    p.init(
        WorkspaceConfig(project_name="Long-context retrieval", venue="iclr"),
        import_reviews(reviews),
    )
    t = WorkspaceTools(p)
    for reviewer, quote in [
        ("R1", "Does retrieval help on the long-context split?"),
        ("R3", "Please compare against a matched baseline."),
    ]:
        t.upsert_issues(
            [
                Issue(
                    id=reviewer + "-W1",
                    reviewer_id=reviewer,
                    original_quote=quote,
                    action_type="experiment",
                    summary="Matched retrieval ablation",
                    overlap_group="Retrieval ablation",
                    priority="high",
                    status="drafted",
                    stance_note="Report the matched split only.",
                )
            ]
        )
    (root / "retrieval.csv").write_text(
        "condition,accuracy\nbaseline,72.6\nretrieval,78.4\n"
    )
    t.bind_metric("M1", "retrieval.csv", ["R1-W1", "R3-W1"], "Matched accuracy")
    for k in ("R1", "R3"):
        t.save_draft(
            k,
            "### Matched retrieval ablation\n\nOn the long-context split, retrieval reaches **{{metric:M1.retrieval_accuracy}}%** accuracy, compared with {{metric:M1.baseline_accuracy}}% without retrieval. Both conditions use the same evaluation set and token budget.\n\n{{table:M1}}\n\nThis comparison does not establish a gain on shorter inputs.",
            [k + "-W1"],
        )
    t.save_draft(
        "common",
        "We report the matched ablation in each response. These illustrative results apply only to the long-context split.",
    )


def replay_result_change(root: Path) -> None:
    """Show which replies need a fresh author decision when a result reverses."""
    project = Project(root)
    editor = WorkspaceTools(project)
    initial_claim = "This matched comparison supports an accuracy gain with retrieval."
    revised_claim = "In the recomputed matched comparison, retrieval lowered accuracy on these inputs."
    targets = ("R1", "R3")
    drafts = project.read().drafts
    templates = {target: drafts[target].template_text for target in targets}
    for target, template in templates.items():
        editor.save_draft(target, f"{template}\n\n{initial_claim}")
    export_replies(project, root / "before", "openreview")

    (root / "retrieval.csv").write_text(
        "condition,accuracy\nbaseline,72.6\nretrieval,70.0\n", encoding="utf-8"
    )
    updates = editor.sync_metrics()
    before_recheck = editor.check_preflight()
    if before_recheck["passed"]:
        raise RuntimeError(
            "Expected preflight to require a review of the changed result"
        )

    # Simulate the two author decisions after reviewing the changed experiment.
    for target, template in templates.items():
        editor.save_draft(target, f"{template}\n\n{revised_claim}")
    export_replies(project, root / "after", "openreview")
    report = {
        "input": "synthetic",
        "updated_drafts": updates["updated_drafts"],
        "changes": updates["changes"],
        "before_author_recheck": before_recheck,
        "after_author_recheck": editor.check_preflight(),
    }
    (root / "recheck.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--recheck", action="store_true", help="Replay a changed shared experiment."
    )
    args = parser.parse_args()
    root = args.output.resolve()
    create(root)
    if args.recheck:
        replay_result_change(root)
