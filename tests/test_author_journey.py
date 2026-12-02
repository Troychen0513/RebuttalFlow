import hashlib
import io
import json
from pathlib import Path
from unittest.mock import MagicMock
from urllib.error import HTTPError

import pytest
from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller.project import Project
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.drafting.share_html import preview, share


def cli(root, *args):
    return CliRunner().invoke(app, ["--project-dir", str(root), *args])


def test_openreview_snapshot_paste_and_followup(tmp_path):
    note = {
        "id": "n1",
        "forum": "forum1",
        "signatures": ["V/Reviewer_123"],
        "invitations": ["V/-/Official_Review"],
        "content": {
            "rating": {"value": 4},
            "confidence": {"value": 3},
            "questions": {"value": "Why?"},
        },
    }
    (tmp_path / "source.json").write_text(
        json.dumps({"forum": {"id": "forum1"}, "reviews": [note]})
    )
    r = cli(tmp_path, "init", "source.json", "--rating-scale", "6")
    assert r.exit_code == 0, r.output
    p = Project(tmp_path)
    raw = p.workspace.root / "reviews/raw_snapshot.json"
    before = raw.read_bytes()
    (tmp_path / "q.txt").write_text("Could you distinguish A from B?\n")
    args = ("review", "add-followup", "R1", "q.txt", "--note-id", "follow1")
    assert cli(tmp_path, *args).exit_code == 0
    log = p.workspace.log.read_bytes()
    assert cli(tmp_path, *args).exit_code == 0 and log == p.workspace.log.read_bytes()
    t = WorkspaceTools(p)
    assert t.get_context("discussion", "R1")[0].raw_text.endswith("B?\n")
    assert t.upsert_issues(
        [
            {
                "id": "Q",
                "reviewer_id": "R1",
                "summary": "clarify",
                "action_type": "clarify",
                "original_quote": "distinguish A from B?",
            }
        ]
    )
    assert (
        p.rebuild().followups["follow1"].reviewer_id == "R1"
        and raw.read_bytes() == before
    )
    assert "follow-up" in t.rebuttal_brief()
    (tmp_path / "q.txt").write_text("Different")
    assert cli(tmp_path, *args).exit_code == 2


def test_copied_openreview_headers(tmp_path):
    body = "OpenReview.net\nOfficial Review of Submission12 by Reviewer ab12\nRating: 4: Accept\nA\nOfficial Review of Submission12 by Reviewer cd34\nRating: 3\nB"
    (tmp_path / "paste.txt").write_text(body)
    assert cli(tmp_path, "init", "paste.txt", "--rating-scale", "6").exit_code == 0
    rows = Project(tmp_path).read().review.reviewers
    assert [(r.reviewer_id, r.rating) for r in rows] == [("R1", 4), ("R2", 3)]
    assert "cd34" not in rows[0].raw_text


def test_full_page_paste_excludes_other_speakers_and_reads_stacked_fields(tmp_path):
    (tmp_path / "page.txt").write_text(
        "Navigation\nOfficial Review of Submission 7 by Reviewer abc\n"
        "Overall Rating:\n4: Borderline accept\nConfidence\n3\nA question.\n"
        "Author Rebuttal by Authors\nNot a reviewer quote!\n"
        "Official Review of Paper #7 by Reviewer def\nRating: 5\nAnother concern.\n"
        "Paper Decision\nNever include the outcome."
    )
    assert cli(tmp_path, "init", "page.txt", "--rating-scale", "6").exit_code == 0
    rows = Project(tmp_path).read().review.reviewers
    assert [(r.rating, r.confidence) for r in rows] == [(4, 3), (5, None)]
    assert (
        "Not a reviewer" not in rows[0].raw_text and "outcome" not in rows[1].raw_text
    )


def test_math_is_offline_and_pack_csp_is_pinned(project, tmp_path):
    t = WorkspaceTools(project)
    t.save_draft("common", r"Energy $E=mc^2$ and `$code$`.")
    html = preview(r"Energy $E=mc^2$ and `$code$`.")
    assert 'class="rf-math' in html and "<code>$code$</code>" in html
    dest = tmp_path / "pack.html"
    share(project, dest)
    pack = dest.read_text()
    assert "sha256-" in pack and "script-src 'unsafe-inline'" not in pack
    assert "katex" in pack and not Path(str(dest) + ".assets").exists()


def test_old_review_pack_identity_is_stable_on_replay(tmp_path):
    (tmp_path / "r.md").write_text("# R1\nOriginal review")
    assert cli(tmp_path, "init", "r.md").exit_code == 0
    p = Project(tmp_path)
    event = json.loads(p.workspace.log.read_bytes().splitlines()[0])
    review = event["changes"]["review"]
    review.pop("scales", None)
    review.pop("forum_id", None)
    for r in review["reviewers"]:
        for name in ("raw_rating", "raw_confidence", "source_note_id"):
            r.pop(name, None)
    p.workspace.log.write_text(json.dumps(event) + "\n")
    expected = hashlib.sha256(
        (json.dumps(review, ensure_ascii=False, indent=2) + "\n").encode()
    ).hexdigest()
    p.rebuild()
    from rebuttalflow.outer_loop.drafting.share_html import review_key

    assert review_key(p) == expected


def test_forum_transport_and_denied_fallback(tmp_path, monkeypatch):
    from rebuttalflow.outer_loop.ingestion import openreview

    opener = MagicMock()
    monkeypatch.setattr(openreview, "build_opener", lambda *args: opener)
    url = "https://openreview.net/forum?id=test1"
    assert cli(tmp_path, "init", "https://example.org/forum?id=bad").exit_code == 2
    assert not opener.open.called
    opener.open.side_effect = HTTPError(url, 403, "denied", None, None)
    result = cli(tmp_path, "init", url)
    assert result.exit_code == 2 and "local JSON" in result.output
    assert not (tmp_path / ".rebuttal").exists()
    opener.open.side_effect = None
    note = {
        "id": "rA",
        "forum": "test1",
        "domain": "NeurIPS.cc/2026/Conference",
        "invitations": ["V/-/Official_Review"],
        "content": {
            "rating": {"value": 4},
            "questions": {"value": "Original question"},
        },
    }
    response = {
        "notes": [
            {
                "id": "test1",
                "details": {"directReplies": [note, {"invitations": ["V/-/Decision"]}]},
            }
        ]
    }
    opener.open.return_value = io.BytesIO(json.dumps(response).encode())
    monkeypatch.setenv("OPENREVIEW_TOKEN", "not-a-real-token")
    assert cli(tmp_path, "init", url).exit_code == 0
    request = opener.open.call_args.args[0]
    assert (
        request.method == "GET"
        if hasattr(request, "method")
        else request.get_method() == "GET"
    )
    assert request.get_header("Authorization") is None
    assert Project(tmp_path).config().rating_scale == 6


@pytest.mark.parametrize(
    "rubric",
    [
        {"min": 1, "max": 1},
        {"min": 0, "max": 5, "borderline": [4, 2]},
        {"min": 0, "max": 5, "labels": {"invalid": 6}},
    ],
)
def test_bad_scale_fails_before_init(tmp_path, rubric):
    (tmp_path / "scale.json").write_text(json.dumps({"rating_scale": rubric}))
    assert cli(tmp_path, "init", "--score-config", "scale.json").exit_code == 2
    assert not (tmp_path / ".rebuttal").exists()


def test_sync_does_not_acknowledge_new_discussion(tmp_path):
    (tmp_path / "r.md").write_text("# R1\nWhy?")
    assert cli(tmp_path, "init", "r.md").exit_code == 0
    p = Project(tmp_path)
    t = WorkspaceTools(p)
    csv = tmp_path / "result.csv"
    csv.write_text("method,score\nA,1\n")
    t.bind_metric("T", csv.name, [])
    t.save_draft("R1", "The reported table:\n\n{{table:T}}")
    p.add_followup("R1", "Can you clarify?", "Q")
    csv.write_text("method,score\nA,1\nB,2\n")
    t.sync_metrics()
    assert "new_followup" in {f["code"] for f in t.check_preflight()["findings"]}
    t.save_draft("R1", "B is now included.\n\n{{table:T}}")
    assert t.check_preflight()["passed"]
