import pytest

from rebuttalflow.controller.project import Project
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.ingestion.text import import_reviews


def test_live_sync_transaction(tmp_path):
    p = Project(tmp_path)
    (tmp_path / "r.md").write_text("# R1\nWhy?\n# R3\nHow?")
    p.init(review=import_reviews(tmp_path / "r.md"))
    t = WorkspaceTools(p)
    path = tmp_path / "result.csv"
    path.write_text("model,acc\nours,78.4\n")
    t.bind_metric("M1", "result.csv", [])
    for target in ("common", "R1", "R3"):
        t.save_draft(target, "Score {{metric:M1.ours_acc:.2f}}\n{{table:M1}}")
    path.write_text("model,acc\nours,65.1\n")
    result = t.sync_metrics()
    assert set(result["updated_drafts"]) == {"common", "R1", "R3"}
    m = p.read().metrics["M1"]
    assert m.previous_scalars["ours_acc"] == 78.4
    for d in p.read().drafts.values():
        assert "65.10" in d.rendered_text and "|ours|65.1|" in d.rendered_text
        assert d.stale_reasons == ["direction_changed:M1"]
    assert "direction_changed" in t.rebuttal_brief()
    history = p.workspace.log.read_bytes()
    assert (
        not t.sync_metrics()["updated_drafts"]
        and history == p.workspace.log.read_bytes()
    )
    path.write_text("a,b\n1,2,3")
    with pytest.raises(ValueError):
        t.sync_metrics()
    assert history == p.workspace.log.read_bytes()


def test_declared_direction_and_flat_json(project, tmp_path):
    t = WorkspaceTools(project)
    source = tmp_path / "result.json"
    source.write_text('{"gain": 0.25}')
    t.bind_metric("M", "result.json", [])
    t.save_draft("common", "gain {{metric:M.gain}}")
    source.write_text('{"scalars":{"gain":0.25},"claim_direction":"refutes"}')
    report = t.sync_metrics()
    assert report["warnings"] == ["direction_changed:M"]
    m = project.read().metrics["M"]
    assert (m.previous_direction, m.claim_direction) == ("supports", "refutes")
