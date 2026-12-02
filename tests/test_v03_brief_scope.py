from rebuttalflow.controller.project import Project
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.ingestion.text import import_reviews
from rebuttalflow.outer_loop.recon.store import recon


def test_reviewer_brief_focuses_on_its_own_and_common_draft(tmp_path):
    path = tmp_path / "reviews.md"
    path.write_text("# R1\nExplain split A.\n# R2\nExplain split B.", encoding="utf-8")
    p = Project(tmp_path)
    p.init(review=import_reviews(path))
    t = WorkspaceTools(p)
    t.upsert_issues(
        [
            {
                "id": "R1-Q1",
                "reviewer_id": "R1",
                "original_quote": "Explain split A.",
                "summary": "Summarize split A",
                "action_type": "experiment",
            },
        ]
    )
    t.save_draft("R1", "Split A answer.")
    for target, metric in [("R2", "M-OTHER"), ("common", "M-SHARED")]:
        data = tmp_path / f"{target}.json"
        data.write_text('{"gain": 10}', encoding="utf-8")
        t.bind_metric(metric, data.name, [])
        t.save_draft(target, "{{metric:" + metric + ".gain}}")
    (tmp_path / "R2.json").write_text('{"gain": 12}', encoding="utf-8")
    t.sync_metrics()
    own, other = recon(
        p,
        ["Shared source", "Other source"],
        {
            "Shared source": ["R1-Q1"],
            "Other source": ["R2"],
        },
        False,
    )
    for key, target, instruction in [
        ("A", "R2", "Exclude this comment."),
        ("B", "common", "Keep common feedback."),
    ]:
        t.manage_feedback(
            "import",
            {
                "comments": [
                    {
                        "comment_id": key,
                        "target": target,
                        "selected_text": "10",
                        "instruction": instruction,
                        "created_at": "2026-01-01T00:00:00Z",
                    }
                ]
            },
        )
    t.manage_feedback(
        "record_redteam",
        {
            "findings": [
                {
                    "finding_id": "F1",
                    "target": "R2",
                    "persona": "reviewer:R2",
                    "severity": "dealbreaker",
                    "critique": "Missing comparison.",
                },
                {
                    "finding_id": "F2",
                    "target": "common",
                    "persona": "ac",
                    "severity": "dealbreaker",
                    "critique": "Clarify the shared setting.",
                },
            ]
        },
    )
    scoped = t.rebuttal_brief("R1", "json")
    assert "M-SHARED" in scoped["Metrics"] and "M-OTHER" not in scoped["Metrics"]
    assert own.ref_id in scoped["Recon"] and other.ref_id not in scoped["Recon"]
    assert (
        "Keep common feedback" in scoped["Feedback"]
        and "Exclude this" not in scoped["Feedback"]
    )
    assert (
        "dealbreakers:common" in scoped["Feedback"]
        and "review drift" not in scoped["Feedback"]
    )
    full = t.rebuttal_brief(format="json")
    assert "M-OTHER" in full["Metrics"] and other.ref_id in full["Recon"]
    assert (
        "Exclude this comment" in full["Feedback"]
        and "review drift" in full["Feedback"]
    )
