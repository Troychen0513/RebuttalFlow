from pathlib import Path

import pytest

from rebuttalflow.controller.project import StateError


def test_history_guards_and_filtering(project, issues, issue_data, tmp_path):
    log = tmp_path / ".rebuttal/state/events.jsonl"
    before = log.read_bytes()
    assert (
        issues.list(
            reviewer="reviewer_2",
            cluster="scaling",
            issue_type="empirical",
            status="new",
        )[0].original_quote
        == "  Where are the results?  "
    )
    assert not issues.list(reviewer="other")
    assert project.status()["issues"] == {"new": 1}
    for key, val in [("id", "R2-W1"), ("status", "closed"), ("human_confirmed", True)]:
        with pytest.raises(StateError):
            issues.create(
                {**issue_data, "id": "other", key: val}, actor="me", reason="test"
            )
    with pytest.raises(StateError) as err:
        issues.transition(
            "R2-W1", "submitted", expected_version=1, reason="skip", actor="me"
        )
    assert err.value.code == "invalid_transition"
    with pytest.raises(StateError):
        issues.show("absent")
    issues.transition(
        "R2-W1",
        "blocked",
        expected_version=1,
        reason="preview",
        actor="me",
        dry_run=True,
    )
    assert log.read_bytes() == before


def test_previous_state_survives_restart_and_rebuild(project, issues):
    for version, target in enumerate(
        ["triaged", "planned", "in_progress", "blocked", "needs_human_review"], start=1
    ):
        issues.transition(
            "R2-W1", target, expected_version=version, reason="test", actor="me"
        )
    project.rebuild()
    with pytest.raises(StateError, match="drafted"):
        issues.transition(
            "R2-W1", "drafted", expected_version=6, reason="test", actor="me"
        )
    issues.transition(
        "R2-W1", "in_progress", expected_version=6, reason="Resolved", actor="me"
    )
    assert issues.show("R2-W1").version == 7


def test_stale_cache_startup_check_and_repair(issues, tmp_path):
    path = tmp_path / ".rebuttal/state/issues.json"
    path.write_bytes(b"{")
    with pytest.raises(StateError, match="rebuild"):
        issues.show("R2-W1")
    assert path.read_bytes() == b"{"
    issues.transition(
        "R2-W1", "triaged", expected_version=1, reason="Reviewed", actor="me"
    )
    assert issues.show("R2-W1").status == "triaged"


def test_diagnostics_and_dry_run_leave_no_changes(issues, issue_data, tmp_path):
    root = tmp_path / ".rebuttal"

    def files():
        return {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}

    before = files()
    for field, operation in [
        (
            "original_quote",
            lambda: issues.create(
                {**issue_data, "original_quote": " "}, actor="me", reason="add"
            ),
        ),
        (
            "reason",
            lambda: issues.transition(
                "R2-W1", "triaged", expected_version=1, actor="me", reason=" "
            ),
        ),
        (
            "expected_version",
            lambda: issues.transition(
                "R2-W1", "triaged", expected_version=0, actor="me", reason="test"
            ),
        ),
        ("filter", lambda: issues.list(issue_type="unknown")),
    ]:
        with pytest.raises(StateError) as err:
            operation()
        diagnostic = err.value.diagnostic()
        assert field in diagnostic["path"]
        assert (
            diagnostic["suggestion"]
            and diagnostic["reason"]
            and err.value.exit_code == 2
        )
    preview = issues.create(
        {**issue_data, "id": "R3-Q1"}, actor="me", reason="preview", dry_run=True
    )
    assert preview.id == "R3-Q1" and before == files()


def test_cannot_manually_approve_or_mark_submitted(issues):
    # Historical Phase 0 records remain readable. New manual audit transitions are forbidden.
    with pytest.raises(StateError, match="audit gate"):
        issues.transition(
            "R2-W1", "audited", expected_version=1, actor="me", reason="skip"
        )
    fixture = Path(__file__).parents[1] / "fixtures/phase0_audited.jsonl"
    issues.project.workspace.log.write_bytes(fixture.read_bytes())
    issues.project.rebuild()
    with pytest.raises(StateError) as err:
        issues.transition(
            "R2-W1",
            "approved",
            expected_version=7,
            actor="human:alice",
            reason="skip gate",
        )
    assert err.value.exit_code == 5 and issues.show("R2-W1").status == "audited"
