import json

import pytest
import yaml
from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller.project import Project
from rebuttalflow.orchestrator.native import WorkspaceTools


def initialize(root, body, *options):
    (root / "reviews.md").write_text(body)
    return CliRunner().invoke(
        app, ["--project-dir", str(root), "init", "reviews.md", *options]
    )


@pytest.mark.parametrize(
    "size,value,expected",
    [
        (6, 4, "high"),
        (6, 5, "medium"),
        (7, 4, "high"),
        (100, 50, "high"),
        (10, 6, "high"),
        (5, 3.5, "high"),
    ],
)
def test_native_scores(tmp_path, size, value, expected):
    body = f"# R1\nRating: {value}/{size}\nConfidence: 4\nQuestion?"
    result = initialize(tmp_path, body, "--rating-scale", str(size))
    assert result.exit_code == 0, result.output
    t = WorkspaceTools(Project(tmp_path))
    profile = t.get_context("reviewer", "R1")
    assert (profile.rating, profile.flip_leverage) == (value, expected)
    assert f"rating {value:g}/{size}" in t.rebuttal_brief()
    assert profile.raw_text.endswith("Question?")


def test_custom_labels_reverse_direction_and_frozen_rubric(tmp_path):
    scales = {
        "rating_scale": {
            "min": -2,
            "max": 2,
            "higher_is_better": False,
            "borderline": [-0.5, 0.5],
            "labels": {"Reject": 2, "Abstain": None},
        },
        "confidence_scale": {"min": 0, "max": 100, "labels": {"Certain": 100}},
    }
    (tmp_path / "scores.yaml").write_text(yaml.safe_dump(scales))
    body = (
        "# R1\nRating: Reject\nConfidence: Certain\nWhy?\n# R2\nRating: Abstain\nWhy?"
    )
    result = initialize(tmp_path, body, "--score-config", "scores.yaml")
    assert result.exit_code == 0, result.output
    p = Project(tmp_path)
    t = WorkspaceTools(p)
    assert t.get_context("reviewer", "R2").rating is None
    assert t.get_context("reviewer", "R1").rating == 2
    assert "Reject" in t.rebuttal_brief()
    # Changing project preferences cannot reinterpret an already imported review.
    cfg = p.workspace.root / "config.yaml"
    data = yaml.safe_load(cfg.read_text())
    data.update(rating_scale=10, confidence_scale=5)
    cfg.write_text(yaml.safe_dump(data))
    assert t.upsert_issues(
        [
            {
                "id": "I1",
                "reviewer_id": "R1",
                "summary": "question",
                "action_type": "clarify",
                "original_quote": "Why?",
            }
        ]
    ) == {"I1": 1.2}
    p.rebuild()
    assert t.get_battle_map()["citation_clarify"][0]["roi_score"] == 1.2


@pytest.mark.parametrize(
    "text", ["7", "-1", "4/10", "No recommendation", "4..5", "NaN"]
)
def test_invalid_score_never_creates_state(tmp_path, text):
    result = initialize(tmp_path, f"# R1\nRating: {text}\n", "--rating-scale", "6")
    assert result.exit_code == 2 and "R1.rating" in result.output
    assert not (tmp_path / ".rebuttal").exists()


def test_json_keeps_original_label_not_present_in_prose(tmp_path):
    (tmp_path / "reviews.json").write_text(
        json.dumps(
            [
                {
                    "reviewer_id": "R1",
                    "text": "Why?",
                    "rating": "4: Borderline accept",
                    "confidence": "3 / 5",
                }
            ]
        )
    )
    args = [
        "--project-dir",
        str(tmp_path),
        "init",
        "reviews.json",
        "--rating-scale",
        "6",
    ]
    assert CliRunner().invoke(app, args).exit_code == 0
    r = WorkspaceTools(Project(tmp_path)).get_context("reviewer", "R1")
    assert r.raw_rating == "4: Borderline accept" and r.raw_confidence == "3 / 5"
    assert r.rating == 4 and r.raw_text == "Why?"
