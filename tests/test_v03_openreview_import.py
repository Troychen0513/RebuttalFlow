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
        app,
        ["--project-dir", str(tmp_path), "init", source.name, "--rating-scale", "10"],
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


def test_openreview_bare_note_list_keeps_existing_json_review_support(tmp_path):
    source = tmp_path / "notes.json"
    source.write_text(
        json.dumps(
            [
                note(
                    "Review-1",
                    "Reviewer_A",
                    "Official_Review",
                    {"review": "Scope question."},
                ),
                note(
                    "Comment-1",
                    "Authors",
                    "Official_Comment",
                    {"comment": "Off-topic."},
                ),
            ]
        ),
        encoding="utf-8",
    )
    (review,) = import_reviews(source).reviewers
    assert review.reviewer_id == "Reviewer_A"
    assert "Scope question." in review.raw_text

    source.write_text(
        json.dumps(
            [
                {
                    "reviewer_id": "R1",
                    "raw_text": "Existing local review.",
                    "invitations": ["Paper/-/Official_Review"],
                    "forum": "Paper",
                    "content": {"review": {"value": "Lookalike metadata"}},
                }
            ]
        ),
        encoding="utf-8",
    )
    (review,) = import_reviews(source).reviewers
    assert (review.reviewer_id, review.raw_text) == ("R1", "Existing local review.")


def test_openreview_submission_details_keep_one_copy_of_each_official_review(tmp_path):
    review_a = note(
        "Review-1", "Reviewer_A", "Official_Review", {"review": "Question A."}
    )
    review_b = note(
        "Review-2", "Reviewer_B", "Official_Review", {"review": "Question B."}
    )
    comment = note(
        "Comment-1", "Authors", "Official_Comment", {"comment": "Author answer."}
    )
    source = tmp_path / "notes.json"
    submission = {
        **note(
            "SubmissionExample", "Authors", "Submission", {"title": "Synthetic paper."}
        ),
        "details": {"replies": [review_a, comment, review_b]},
    }
    source.write_text(json.dumps({"notes": [review_a, submission]}), encoding="utf-8")
    result = CliRunner().invoke(
        app, ["--project-dir", str(tmp_path), "init", source.name]
    )
    assert result.exit_code == 0, result.output
    reviews = Project(tmp_path).rebuild().review.reviewers
    assert [entry.reviewer_id for entry in reviews] == ["Reviewer_A", "Reviewer_B"]
    assert "Question A." in reviews[0].raw_text and "Question B." in reviews[1].raw_text
    assert all("Author answer." not in entry.raw_text for entry in reviews)


def test_openreview_rejects_conflicting_repeated_notes_or_wrong_nested_forum(tmp_path):
    import pytest

    review = note(
        "Review-1", "Reviewer_A", "Official_Review", {"review": "Question A."}
    )
    other_forum = {**review, "forum": "OtherForum"}
    altered = {**review, "content": {"review": {"value": "Changed question."}}}
    submission = note("SubmissionExample", "Authors", "Submission", {"title": "Demo"})
    source = tmp_path / "notes.json"
    source.write_text(
        json.dumps({"notes": [{**submission, "details": {"replies": [other_forum]}}]}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="match its submission forum"):
        import_reviews(source)

    source.write_text(
        json.dumps(
            {"notes": [review, {**submission, "details": {"replies": [altered]}}]}
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Conflicting OpenReview note"):
        import_reviews(source)
