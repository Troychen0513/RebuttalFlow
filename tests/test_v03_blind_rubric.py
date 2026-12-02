from rebuttalflow.controller.project import Project
from rebuttalflow.controller.redteam import packet
from rebuttalflow.orchestrator.blind import run_blind
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.ingestion.text import import_reviews


def test_blind_rubric_reaches_the_adapter_and_stays_on_a_checkable_concern(
    tmp_path, monkeypatch
):
    reviews = tmp_path / "reviews.md"
    reviews.write_text(
        "# R1\nWhich split?\n# R2\nDid you check latency?", encoding="utf-8"
    )
    p = Project(tmp_path)
    p.init(review=import_reviews(reviews))
    t = WorkspaceTools(p)
    t.save_draft("R1", "Accuracy improves on A.")
    t.save_draft("R2", "Latency was not measured.")
    t.save_draft("common", "The comparison used a fixed budget.")

    def fake(role, instruction, context, schema, archive, timeout, *, fictional):
        assert not fictional
        assert instruction == context["instruction"]
        assert (
            "quote" in instruction
            and "evidence" in instruction
            and "action" in instruction
        )
        assert "tentative" in instruction
        assert set(context["responses"]) == {"R1", "common"}
        assert context["review"].strip() == "Which split?"
        return '{"findings":[{"target":"R1","severity":"major","critique":"Identify split A in the evaluation table."}]}'

    monkeypatch.setattr("rebuttalflow.adapters.codex_json.request", fake)
    current = run_blind(p, "R1", "codex")
    assert current["redteam"][0].critique == "Identify split A in the evaluation table."
    assert current["redteam"][0].predicted_score_shift is None
    ac = packet(p, "ac")
    assert "contradictions" in ac["instruction"] and "quote" in ac["instruction"]
    assert set(ac["responses"]) == {"R1", "R2", "common"}
