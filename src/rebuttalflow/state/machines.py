import hashlib
from collections.abc import Iterable

from rebuttalflow.models.issue import Issue
from rebuttalflow.models.review import FollowUp, ReviewSnapshot


def validate_followup(note: FollowUp, review: ReviewSnapshot | None) -> None:
    if not review or not any(
        r.reviewer_id == note.reviewer_id for r in review.reviewers
    ):
        raise ValueError("Unknown reviewer")
    if (
        not note.raw_text.strip()
        or hashlib.sha256(note.raw_text.encode()).hexdigest() != note.note_hash
    ):
        raise ValueError("Invalid follow-up text or hash")


def validate_issue(
    issue: Issue,
    previous: Issue | None,
    review: ReviewSnapshot | None,
    followups: Iterable[FollowUp] = (),
) -> None:
    owners = {r.reviewer_id: r.raw_text for r in review.reviewers} if review else {}
    if issue.reviewer_id not in owners or (
        issue.original_quote not in owners[issue.reviewer_id]
        and not any(
            f.reviewer_id == issue.reviewer_id and issue.original_quote in f.raw_text
            for f in followups
        )
    ):
        raise ValueError("Issue must quote its reviewer verbatim")
    if previous and (previous.reviewer_id, previous.original_quote) != (
        issue.reviewer_id,
        issue.original_quote,
    ):
        raise ValueError("Cannot alter the original quote or reviewer")


def validate_review(review: ReviewSnapshot) -> None:
    keys = [r.reviewer_id.casefold() for r in review.reviewers]
    if "common" in keys or len(keys) != len(set(keys)):
        raise ValueError("Duplicate or reserved reviewer ID")
    for r in review.reviewers:
        if hashlib.sha256(r.raw_text.encode()).hexdigest() != r.note_hash:
            raise ValueError("Reviewer text does not match its note hash")
