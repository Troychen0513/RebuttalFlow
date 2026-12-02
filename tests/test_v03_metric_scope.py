import json

import pytest

from rebuttalflow.orchestrator.native import WorkspaceTools


@pytest.mark.parametrize(
    "before, after", [("long context", "mixed context"), (5, "not measured")]
)
def test_scope_changes_flag_bound_replies_for_author_review(
    project, tmp_path, before, after
):
    t = WorkspaceTools(project)
    source = tmp_path / "result.json"
    rows = [{"model": "matched", "gain": 2}]
    source.write_text(
        json.dumps({"rows": rows, "scalars": {"setting": before}}), encoding="utf-8"
    )
    t.bind_metric("M1", source.name, [])
    template = (
        "We used {{metric:M1.setting}}. The comparison matched the initial setting."
    )
    t.save_draft("common", template)
    assert t.check_preflight()["passed"]

    source.write_text(
        json.dumps({"rows": rows, "scalars": {"setting": after}}), encoding="utf-8"
    )
    report = t.sync_metrics()
    assert report["changes"]["M1"]["setting"] == [before, after]
    assert report["warnings"] == ["direction_changed:M1"]
    assert report["updated_drafts"] == ["common"]
    draft = project.rebuild().drafts["common"]
    assert str(after) in draft.rendered_text
    assert draft.stale_reasons == ["direction_changed:M1"]
    assert not t.check_preflight()["passed"]
    t.save_draft("common", "This comparison used {{metric:M1.setting}}.")
    assert t.check_preflight()["passed"]


def test_minor_numeric_update_with_unchanged_context_keeps_existing_no_review_path(
    project, tmp_path
):
    t = WorkspaceTools(project)
    source = tmp_path / "result.json"
    source.write_text('{"setting":"long context","gain":90}', encoding="utf-8")
    t.bind_metric("M1", source.name, [])
    t.save_draft("common", "Gain {{metric:M1.gain}} on {{metric:M1.setting}}.")
    source.write_text('{"setting":"long context","gain":91}', encoding="utf-8")
    assert t.sync_metrics()["warnings"] == []
    assert project.read().drafts["common"].rendered_text == "Gain 91 on long context."
    assert t.check_preflight()["passed"]
