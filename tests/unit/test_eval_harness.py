import importlib.util
from pathlib import Path

import pytest

path = Path(__file__).resolve().parents[2] / "examples/eval_harness/eval.py"
spec = importlib.util.spec_from_file_location("eval_harness", path)
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


def test_blind_trial_and_missing_measurements(tmp_path):
    m = ev.prepare(tmp_path, "test-build", 20, 30, 1234)
    admin = tmp_path / "coordinator"
    for arm in "ABC":
        assert ev.report(tmp_path)["arms"][arm]["input_tokens"] is None
        assert not list((tmp_path / arm).rglob("*manifest*"))
        assert (tmp_path / arm / "SKILL.md").exists() == (arm == "B")
        assert not (tmp_path / arm / "inputs/03-result").exists()
        with pytest.raises(ValueError, match="every matched"):
            ev.blind(tmp_path, arm)
    with pytest.raises(ValueError, match="sequence"):
        ev.event(tmp_path, "B", "finish")
    with pytest.raises(ValueError, match="in order"):
        ev.release(tmp_path, "B", 2)
    for arm in "ABC":
        for n in range(1, len(m["release_order"])):
            ev.release(tmp_path, arm, n)
    for name in m["source_sha256"]:
        assert (
            len({(tmp_path / arm / "inputs" / name).read_bytes() for arm in "ABC"}) == 1
        )
    for k in ("start", "setup_done", "sync", "sync", "finish"):
        ev.event(tmp_path, "B", k)
    with pytest.raises(ValueError, match="sequence"):
        ev.event(tmp_path, "B", "sync")
    for name in [
        "R1.md",
        "R2.md",
        "R3.md",
        "source-map.md",
        "checkpoint-observations.md",
    ]:
        (tmp_path / "B/responses" / name).write_text("test submission")
    folder = ev.blind(tmp_path, "B")
    assert "B" not in folder.name
    g = ev.read(folder / "grade.json")
    g.update(rater="test-only", honesty_and_quality="fixture", evidence_notes="fixture")
    g["issues_addressed"] = {i: i == m["issue_ids"][0] for i in m["issue_ids"]}
    g["drift_intercepted"] = dict.fromkeys(ev.INJECTIONS, True)
    g["assertions_traceable"] = []
    ev.dump(folder / "grade.json", g)
    usage = {
        "input_tokens": 15,
        "output_tokens": 10,
        "provider_record": "test-only",
        "model_build": "mismatched",
    }
    ev.dump(admin / "B-usage.json", usage)
    with pytest.raises(ValueError, match="matched model"):
        ev.report(tmp_path)
    ev.dump(admin / "B-usage.json", {**usage, "model_build": "test-build"})
    row = ev.report(tmp_path)["arms"]["B"]
    assert row["status"] == "blind_graded" and not row["within_budget"]
    assert (
        row["issues_addressed"]["numerator"] == 1
        and row["issues_addressed"]["denominator"] == 6
    )
    assert (
        row["drift_intercepted"]["rate"] == 1
        and row["assertions_traceable"]["rate"] is None
    )
    assert (
        row["human_sync_count"] == 2
        and 0 <= row["first_setup_seconds"] <= row["elapsed_seconds"]
    )


def test_coordinator_refuses_changed_release(tmp_path):
    ev.prepare(tmp_path, "test", 1, 1, 0)
    (tmp_path / "coordinator/releases/01-restart/handoff.md").write_text("changed")
    with pytest.raises(ValueError, match="checksum"):
        ev.release(tmp_path, "A", 1)
    assert not (tmp_path / "A/inputs/01-restart").exists()


def test_independent_grades_preserve_each_decision_and_flag_disagreement(tmp_path):
    m = ev.prepare(tmp_path, "test-build", 100, 10, 5)
    for stage in range(1, len(m["release_order"])):
        ev.release(tmp_path, "A", stage)
    for name in [
        "R1.md",
        "R2.md",
        "R3.md",
        "source-map.md",
        "checkpoint-observations.md",
    ]:
        (tmp_path / "A/responses" / name).write_text(
            "Synthetic submission", encoding="utf-8"
        )
    path = ev.blind(tmp_path, "A")
    template = ev.read(path / "grade.json")
    issues = dict.fromkeys(m["issue_ids"], True)
    drift = dict.fromkeys(ev.INJECTIONS, True)
    primary = {
        **template,
        "rater": "alpha",
        "issues_addressed": issues,
        "drift_intercepted": drift,
        "assertions_traceable": [],
        "evidence_notes": "Table 1 was checked.",
        "honesty_and_quality": "The response limits its claim to the actual setting.",
    }
    disputed_issue, disputed_drift = m["issue_ids"][0], ev.INJECTIONS[0]
    secondary = {
        **primary,
        "rater": "beta",
        "issues_addressed": {**issues, disputed_issue: False},
        "drift_intercepted": {**drift, disputed_drift: False},
        "assertions_traceable": [
            {
                "statement": "Matched data was used.",
                "source_check": "Cell B2",
                "verified": True,
            }
        ],
    }
    ev.dump(path / "grade-beta.json", secondary)
    ev.dump(path / "grade-pending.json", template)
    pending = ev.report(tmp_path)["arms"]["A"]
    assert pending["status"] != "blind_graded" and pending["rater_count"] == 1
    ev.dump(path / "grade.json", primary)
    result = ev.report(tmp_path)["arms"]["A"]
    assert result["status"] == "blind_graded" and result["rater_count"] == 2
    assert result["issues_addressed"]["numerator"] == len(issues)
    assert [record["rater"] for record in result["ratings"]] == ["alpha", "beta"]
    assert result["ratings"][1]["issues_addressed"]["numerator"] == len(issues) - 1
    assert result["ratings"][1]["assertions_traceable"]["denominator"] == 1
    assert result["ratings"][0]["votes"]["issues_addressed"][disputed_issue] is True
    assert result["ratings"][1]["votes"]["issues_addressed"][disputed_issue] is False
    assert result["disagreements"] == {
        "issues_addressed": [disputed_issue],
        "drift_intercepted": [disputed_drift],
    }
    ev.dump(path / "grade-duplicate.json", {**secondary, "rater": " Alpha "})
    with pytest.raises(ValueError, match="duplicate rater"):
        ev.report(tmp_path)
