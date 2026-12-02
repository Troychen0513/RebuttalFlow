import json

import pytest

from rebuttalflow.controller.project import Project
from rebuttalflow.controller.redteam import packet
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.drafting.share_html import share
from rebuttalflow.outer_loop.ingestion.text import import_reviews


def test_packet_whitelist_and_round_trip(tmp_path):
    p = Project(tmp_path)
    path = tmp_path / "reviews.md"
    path.write_text("# R1\nReview ONE\n# R2\nHidden TWO\n")
    p.init(review=import_reviews(path))
    t = WorkspaceTools(p)
    t.save_draft("common", "Common.")
    t.save_draft("R1", "Secret old draft")
    t.save_draft("R1", "Now public.")
    t.save_draft("R2", "Other reply.")
    pack = tmp_path / "review.html"
    share(p, pack)
    assert (
        "Now public." in pack.read_text() and "Secret old draft" not in pack.read_text()
    )
    row = {
        "comment_id": "C1",
        "author": "Advisor",
        "target": "R1",
        "selected_text": "Now",
        "instruction": "Elaborate",
        "created_at": "2025-01-01T00:00:00Z",
    }
    t.manage_feedback("import", {"comments": [row]})
    t.manage_feedback("resolve", {"comment_id": "C1"})
    t.manage_feedback("import", {"comments": [row]})
    assert p.read().comments["C1"].status == "applied"
    blind = json.dumps(packet(p, "R1"))
    assert "Review ONE" in blind and "Now public." in blind and "Common." in blind
    assert all(
        x not in blind
        for x in ["Secret old draft", "Other reply.", "Hidden TWO", "Elaborate"]
    )
    assert "Other reply." in json.dumps(packet(p, "ac"))
    with pytest.raises(ValueError):
        packet(p, "R999")


def test_pack_only_appends_tables_not_embedded(project, tmp_path):
    t = WorkspaceTools(project)
    for key in ("M1", "M2"):
        (tmp_path / f"{key}.json").write_text(json.dumps({"method": key, "gain": 1}))
        t.bind_metric(key, f"{key}.json", [])
    t.save_draft("common", "{{metric:M2.gain}}\n\n{{table:M1}}")
    path = tmp_path / "review.html"
    share(project, path)
    html = path.read_text()
    assert html.count("<table>") == 1 and html.count('<table class="live-table"') == 1
    assert html.count("<td>M1</td>") == html.count("<td>M2</td>") == 1
