import hashlib
import json

from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller.project import Project
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.ingestion.text import import_reviews


def note(note_id, handle, kind, fields, *, forum="SubmissionExample"):
    base = "Example.org/2026/Conference/Submission9"
    return {
        "id": note_id,
        "forum": forum,
        "replyto": forum,
        "invitations": [f"{base}/-/{kind}", "Example.org/2026/Conference/-/Edit"],
        "signatures": [f"{base}/{handle}"],
        "content": {key: {"value": value} for key, value in fields.items()},
    }


def test_init_imports_official_openreview_notes_and_preserves_author_facing_fields(
    tmp_path,
):
    example = "Could you report split A?\r\nBoth settings seem relevant.\r\n"
    review = note(
        "Rev-2",
        "Reviewer_M4a",
        "Official_Review",
        {
            "summary": "A matched comparison.",
            "weaknesses": "The result table omits one condition.",
            "questions": example,
            "rating": "6: Marginally above the threshold",
            "confidence": 4,
            "reviewer_identity": "~Example_Name1",
        },
    )
    owner = note(
        "Rev-1",
        "Program_Chairs",
        "Review",
        {"review": "Please scope the conclusion.", "recommendation": "5: Borderline"},
    )
    notes = [
        note("Meta", "Area_Chairs", "Meta_Review", {"review": "Private deliberation."}),
        review,
        note("Reply", "Authors", "Official_Comment", {"comment": "Author discussion."}),
        owner,
        {
            **note(
                "Deleted", "Reviewer_gone", "Official_Review", {"review": "Withdrawn."}
            ),
            "ddate": 1,
        },
    ]
    source = tmp_path / "notes.json"
    source.write_text(json.dumps({"notes": notes}), encoding="utf-8")
    result = CliRunner().invoke(
        app, ["--project-dir", str(tmp_path), "init", source.name]
    )
    assert result.exit_code == 0, result.output
    p = Project(tmp_path)
    first, second = p.rebuild().review.reviewers
    assert (first.reviewer_id, first.rating, first.confidence) == ("Reviewer_M4a", 6, 4)
    assert first.summary == "A matched comparison."
    assert "## Weaknesses\nThe result table omits one condition." in first.raw_text
    assert example in first.raw_text
    assert "~Example_Name1" not in first.raw_text
    assert first.note_hash == hashlib.sha256(first.raw_text.encode()).hexdigest()
    assert (second.reviewer_id, second.rating) == ("R-Rev-1", 5)

    quote = "Could you report split A?\r\nBoth settings seem relevant."
    WorkspaceTools(p).upsert_issues(
        [
            {
                "id": "M4a-W1",
                "reviewer_id": first.reviewer_id,
                "original_quote": quote,
                "summary": "Report split A",
                "action_type": "clarify",
            }
        ]
    )
    assert p.rebuild().issues["M4a-W1"].original_quote == quote


def test_mixed_forums_do_not_initialize_an_openreview_workspace(tmp_path):
    source = tmp_path / "notes.json"
    source.write_text(
        json.dumps(
            {
                "notes": [
                    note(
                        "One", "Reviewer_A", "Official_Review", {"review": "Question A"}
                    ),
                    note(
                        "Two",
                        "Reviewer_B",
                        "Official_Review",
                        {"review": "Question B"},
                        forum="OtherForum",
                    ),
                ]
            }
        ),
        encoding="utf-8",
    )
    result = CliRunner().invoke(
        app, ["--project-dir", str(tmp_path), "init", source.name]
    )
    assert result.exit_code == 2
    assert "one OpenReview forum" in result.stderr
    assert not Project(tmp_path).workspace.root.exists()


def test_openreview_notes_without_an_official_review_are_reported(tmp_path):
    import pytest

    source = tmp_path / "notes.json"
    source.write_text(
        json.dumps(
            {
                "notes": [
                    note(
                        "One",
                        "Authors",
                        "Author_Response",
                        {"review": "An author response"},
                    ),
                ]
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="No official reviews"):
        import_reviews(source)
