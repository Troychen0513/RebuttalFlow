import hashlib

import pytest

from rebuttalflow.outer_loop.ingestion.text import import_reviews


@pytest.mark.parametrize("fence", ["````", "~~~~"])
def test_fenced_reviewer_headings_are_part_of_the_original_quote(tmp_path, fence):
    path = tmp_path / "reviews.markdown"
    example = f"Example ä:\r\n{fence}\r\n{fence[:3]}\r\n# Reviewer 2\r\n{fence}\r\n"
    path.write_bytes(("# R1\r\n" + example + "## Reviewer 2\r\nSecond.").encode())
    first, second = import_reviews(path).reviewers
    assert (first.reviewer_id, second.reviewer_id) == ("R1", "R2")
    expected = "\n" + example
    assert first.raw_text == expected
    assert first.note_hash == hashlib.sha256(expected.encode()).hexdigest()
    assert second.raw_text == "\nSecond."


def test_only_a_fenced_heading_keeps_the_default_reviewer(tmp_path):
    path = tmp_path / "review.md"
    content = "Example\n~~~md\n# R9\n~~~\n"
    path.write_text(content, encoding="utf-8", newline="")
    (reviewer,) = import_reviews(path).reviewers
    assert reviewer.reviewer_id == "R1"
    assert reviewer.raw_text == content
