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


@pytest.mark.parametrize(
    "payload",
    [
        '{"gain": 1, "gain": 2}',
        '{"rows": [{"model": "ours", "gain": 1, "gain": 2}]}',
        '{"scalars": {"gain": NaN}}',
        '{"gain": Infinity}',
        '{"gain": -Infinity}',
        '{"gain": 1e400}',
    ],
)
def test_invalid_json_measurements_leave_last_good_binding_intact(
    project, tmp_path, payload
):
    tools = WorkspaceTools(project)
    source = tmp_path / "scores.json"
    source.write_text('{"gain": 1e-3, "n": 9007199254740993}')
    tools.bind_metric("M", source.name, [])
    tools.save_draft("common", "Gain {{metric:M.gain}}")
    history = project.workspace.log.read_bytes()
    source.write_text(payload)
    with pytest.raises(ValueError):
        tools.sync_metrics()
    assert project.workspace.log.read_bytes() == history
    saved = project.rebuild()
    assert saved.metrics["M"].scalars["n"] == 9007199254740993
    assert saved.drafts["common"].rendered_text == "Gain 0.001"


def test_explicit_scalar_wins_on_bind_and_sync(project, tmp_path):
    t = WorkspaceTools(project)
    path = tmp_path / "scores.json"
    path.write_text('{"gain":2,"acc":80}')
    t.bind_metric("M", "scores.json", [], scalars={"gain": 0})
    t.save_draft("common", "{{metric:M.gain}} / {{metric:M.acc}}")
    assert project.read().drafts["common"].rendered_text == "0 / 80"
    path.write_text('{"gain":4,"acc":81}')
    t.sync_metrics()
    state = project.rebuild()
    assert state.drafts["common"].rendered_text == "0 / 81"
    assert state.metrics["M"].rows[0]["gain"] == 4


def test_sync_repairs_legacy_override_without_editing_history(project, tmp_path):
    from rebuttalflow.controller.project import Changes

    t = WorkspaceTools(project)
    (tmp_path / "x.json").write_text('{"gain":2}')
    t.bind_metric("M", "x.json", [])
    # Recreate a pre-fix card: override recorded, but its effective value lost.
    project.transact(
        "legacy_bind",
        lambda s: Changes(
            metrics={
                "M": s.metrics["M"].model_copy(update={"scalar_overrides": {"gain": 9}})
            }
        ),
    )
    t.save_draft("common", "Gain: {{metric:M.gain}}")
    history = project.workspace.log.read_bytes()
    assert t.sync_metrics()["updated_drafts"] == ["common"]
    assert project.rebuild().drafts["common"].rendered_text == "Gain: 9"
    assert project.workspace.log.read_bytes().startswith(history)
    assert not t.sync_metrics()["updated_drafts"]
