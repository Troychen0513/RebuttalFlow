import io
import json

import pytest

from rebuttalflow.controller.project import Project
from rebuttalflow.mcp.server import TOOLS, serve
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.ingestion.text import import_reviews


@pytest.fixture
def native(tmp_path):
    path = tmp_path / "reviews.md"
    path.write_text(
        "".join(
            f"# R{i}\nRating: 5\nWhere is the ablation? Read Table 2.\n"
            for i in (1, 2, 3)
        )
    )
    p = Project(tmp_path)
    p.init(review=import_reviews(path))
    return WorkspaceTools(p)


def issues():
    return [
        {
            "id": f"R{i}-W1",
            "reviewer_id": f"R{i}",
            "original_quote": "Where is the ablation?",
            "summary": "Ablation",
            "action_type": "experiment",
            "overlap_group": "shared",
            "priority": "high",
        }
        for i in (1, 2, 3)
    ]


def test_roi_and_quote_immutability(native):
    items = issues()
    items.append(
        {
            "id": "R1-W2",
            "reviewer_id": "R1",
            "original_quote": "Read Table 2.",
            "summary": "Present",
            "action_type": "pdf_refute",
            "pdf_anchor": "p.3 Table 2",
        }
    )
    native.upsert_issues(items)
    battle = native.get_battle_map()
    assert battle["experiments"][0]["reviewers"] == ["R1", "R2", "R3"]
    assert battle["experiments"][0]["roi_score"] > 2 and battle["pdf_refute"][0][
        "pdf_anchors"
    ] == ["p.3 Table 2"]
    with pytest.raises(ValueError, match="quote"):
        native.upsert_issues([{**items[0], "original_quote": "Read Table 2."}])
    assert len(native.rebuttal_brief().encode()) < 800
    assert len(native.rebuttal_brief(format="json")) == 6


def test_stdio(native):
    messages = [
        {"id": 1, "method": "initialize"},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list"},
        {"id": 3, "method": "tools/call", "params": {"name": "rebuttal_brief"}},
        {"id": 4, "method": "tools/call", "params": {"name": "submit"}},
    ]
    out = io.StringIO()
    serve(
        native.project,
        stdin=io.StringIO(
            "".join(json.dumps({"jsonrpc": "2.0", **m}) + "\n" for m in messages)
        ),
        stdout=out,
    )
    replies = [json.loads(x) for x in out.getvalue().splitlines()]
    assert len(replies) == 4 and len(TOOLS) == 10
    assert [x["name"] for x in replies[1]["result"]["tools"]] == list(TOOLS)
    assert not replies[2]["result"]["isError"] and "error" in replies[3]
