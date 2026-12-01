from rebuttalflow.models.issue import Issue
from rebuttalflow.models.review import ReviewSnapshot


def validate_issue(
    issue: Issue, previous: Issue | None, review: ReviewSnapshot | None
) -> None:
    owners = {r.reviewer_id: r.raw_text for r in review.reviewers} if review else {}
    if (
        issue.reviewer_id not in owners
        or issue.original_quote not in owners[issue.reviewer_id]
    ):
        raise ValueError("Issue must quote its reviewer verbatim")
    if previous and (previous.reviewer_id, previous.original_quote) != (
        issue.reviewer_id,
        issue.original_quote,
    ):
        raise ValueError("Cannot alter the original quote or reviewer")
