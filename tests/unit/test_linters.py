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

    def check_text(text, *, level="FAIL", target=None, **rules):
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
        return {
            f.rule
            for f in report.findings
            if f.level == level and (target is None or f.target == target)
        }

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
        "We thank Alice for the feedback.",
        "We thank Reviewer Alice for the feedback.",
        "We thank the reviewer and the program chair for feedback.",
        "We thank the reviewer for feedback and alice for funding.",
        "We thank the reviewer for feedback, and alice for funding.",
        "We thank the reviewer for advice from Dr Smith.",
        "We thank the reviewer for feedback from our university.",
        "We thank the reviewer for the comments. We thank our collaborators.",
    ],
)
def test_anonymity_findings(lint, text):
    assert "anonymity_linter" in lint(text, allow_external_links=True)


@pytest.mark.parametrize(
    "text",
    [
        "We thank the anonymous reviewer for the feedback and for requesting a comparison.",
        "We thank Reviewer 1 for the constructive feedback.",
        "We thank Reviewer #2 for the thoughtful, detailed comments.",
        "We thank the anonymous reviewer #2 for the thoughtful comments.",
        "We thank all the reviewers for their time.",
        "We thank Reviewer R1 for raising this question.",
        "We thank Reviewer x9K2 for the helpful suggestions.",
        "We thank all reviewers for their time and helpful comments.",
        "We thank the reviewer for the comments, and we address each below.",
    ],
)
def test_ordinary_reviewer_thanks_warns_without_blocking(lint, text):
    assert "anonymity_linter" not in lint(text)
    assert "anonymity_linter" in lint(text, level="WARN", target="b")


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


def test_unrelated_claim_mapping_cannot_clear_empirical_assertion(ready_draft):
    from rebuttalflow.controller.responses import Responses
    from rebuttalflow.models.claim import ClaimRecord
    from rebuttalflow.models.evidence import Evidence

    with ready_draft.session() as state:
        bundle = Responses(ready_draft).inputs(state)
    [draft] = bundle.drafts
    draft.text += " Our method outperforms the baseline [C001, E001]."
    bundle.files[draft.block_id] = draft.text
    bundle.evidence["E001"] = Evidence(
        evidence_id="E001",
        source_run_ids=["run1"],
        task_id="T1",
        protocol_hash="sha256:" + "a" * 64,
        issue_ids=["different-issue"],
        metrics={},
        human_verified=True,
        validation_status="validated",
    )
    bundle.claims["C001"] = ClaimRecord(
        claim_id="C001",
        statement="A separate comparison",
        paper_location="Table 1",
        claim_type="empirical",
        supporting_evidence_ids=["E001"],
        confidence_status="confirmed",
        version=1,
        confirmed_by="human:test",
    )
    assert not check(bundle).passed
    bundle.evidence["E001"].issue_ids = [draft.issue_ids[0]]
    assert check(bundle).passed


def test_response_only_does_not_waive_science_or_bind_a_phantom_pdf(ready_draft):
    from rebuttalflow.controller.responses import Responses

    with ready_draft.session() as state:
        bundle = Responses(ready_draft).inputs(state)
    bundle.response_only = True
    bundle.build = None
    draft = bundle.drafts[0]
    draft.text = "Our method outperforms the baseline."
    bundle.files[draft.block_id] = draft.text
    failures = {f.rule for f in check(bundle).findings if f.level == "FAIL"}
    assert failures == {
        "evidence_ref_linter",
        "version_sync_linter",
        "latex_ref_linter",
    }
    draft.pdf_hash = None
    draft.paper_edit_locations = ["Reworded the assumptions paragraph"]
    assert not check(bundle).passed
    draft.text = draft.no_evidence_reason
    bundle.files[draft.block_id] = draft.text
    assert not check(bundle).passed
    draft.paper_edit_locations = []
    assert check(bundle).passed
