from rebuttalflow.models.response import LockedSpan
from rebuttalflow.orchestrator.native import WorkspaceTools


def test_squeeze_keeps_the_live_source_of_a_locked_number(project, tmp_path):
    tools = WorkspaceTools(project)
    (tmp_path / "scores.json").write_text('{"gain": 1.25}', encoding="utf-8")
    tools.bind_metric("M1", "scores.json", [])
    binding = "{{metric:M1.gain:.2f}}"
    tools.save_draft(
        "common",
        f"We measured a gain of {binding} on the matched split.",
        locked_spans=[
            LockedSpan(id="gain", text=binding),
            LockedSpan(id="scope", text="matched split"),
        ],
    )
    history = project.workspace.log.read_bytes()
    copied = tools.check_preflight("common", "Gain 1.25 on the matched split.")
    assert not copied["passed"] and copied["missing_locked_spans"] == [binding]
    shorter = tools.check_preflight("common", f"Gain {binding} on the matched split.")
    assert shorter["passed"] and shorter["missing_locked_spans"] == []
    assert project.workspace.log.read_bytes() == history


def test_squeeze_keeps_a_locked_table_binding_and_reports_unresolved_tokens(
    project, tmp_path
):
    tools = WorkspaceTools(project)
    (tmp_path / "scores.json").write_text('{"gain": 1.25}', encoding="utf-8")
    tools.bind_metric("M1", "scores.json", [])
    binding = "{{table:M1}}"
    draft = tools.save_draft(
        "common", binding, locked_spans=[LockedSpan(id="table", text=binding)]
    )
    assert not tools.check_preflight("common", draft["draft"].rendered_text)["passed"]
    candidate = binding + "\n\n{{metric:M1.unknown}} and {{table:M2}}"
    report = tools.check_preflight("common", candidate)
    assert not report["passed"]
    assert report["missing_locked_spans"] == []
    assert report["unresolved_bindings"] == ["{{metric:M1.unknown}}", "{{table:M2}}"]
    assert tools.check_preflight()["passed"]
