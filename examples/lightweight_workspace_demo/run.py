"""Create a new, entirely synthetic v0.3 workspace for local browser review."""

import argparse
from pathlib import Path

from rebuttalflow.controller.project import Project
from rebuttalflow.models.issue import Issue
from rebuttalflow.models.workspace import WorkspaceConfig
from rebuttalflow.orchestrator.native import WorkspaceTools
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    create(parser.parse_args().output)
