import pytest

from rebuttalflow.controller.responses import AuditInput
from rebuttalflow.models.config import VenueConfig
from rebuttalflow.models.response import RegisteredDraft
from rebuttalflow.models.review import ArchiveEntry
from rebuttalflow.outer_loop.linters import REMINDER, check


@pytest.fixture
def lint():
    archive = ArchiveEntry(
        snapshot_id="snapshot_20261129_120000",
        fetched_at="2026-11-29T12:00:00Z",
        forum_id="f",
        source="mock",
        note_hashes={"n": "h"},
        raw_hash="r",
        rules_hash="s",
        reviewers={"n": "R1"},
    )

    def check_text(text, **rules):
        draft = RegisteredDraft(
            block_id="b",
            target_reviewer="R1",
            issue_ids=["I1"],
            version=1,
            draft_path="drafts/reviewer_R1.md",
            text=text,
        )
        report = check(
            AuditInput(
                VenueConfig(verified_by_human=True, **rules),
                archive,
                {},
                [draft],
                {"b": text},
                {},
            )
        )
        assert any(f.message == REMINDER for f in report.findings)
        return {f.rule for f in report.findings if f.level == "FAIL"}

    return check_text


@pytest.mark.parametrize(
    "text",
    [
        "https://github.com/me/project",
        "https://my-page.example/work",
        "author@example.org",
        "Author: Example",
        "Our institution is nearby.",
        "Acknowledgments: thank you.",
        "Example University",
    ],
)
def test_anonymity_findings(lint, text):
    assert "anonymity_linter" in lint(text, allow_external_links=True)


def test_linter_boundaries(lint):
    assert "char_limit_linter" not in lint("éβa", character_limit=3)
    assert "char_limit_linter" in lint("éβab", character_limit=3)
    assert "anonymity_linter" not in lint(
        "See https://doi.org/10.1000/example", allow_external_links=True
    )
    assert "basic_ref_linter" not in lint("See Fig. 2, Sec. 3 and Table 1.")
    for text in ("See Table [].", r"See \ref{}.", "See Figure ??.", "See Section TBD"):
        assert "basic_ref_linter" in lint(text)
    assert "evidence_ref_linter" in lint("Based on [E123].")
    assert "coverage_linter" in lint("No mapped issue exists.")
