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
