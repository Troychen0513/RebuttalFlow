import json
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller.responses import Responses
from rebuttalflow.controller.reviews import Reviews
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.models.issue import TriageProposal
from rebuttalflow.models.response import DraftInput
from rebuttalflow.outer_loop.ingestion import LocalJsonReviewSource, fetch
from rebuttalflow.outer_loop.paper import compile_paper

FIX = Path(__file__).parent / "fixtures/golden_rebuttal"


def configure_test_rebuttal_target(p):
    cfg = p.validate_config().model_dump(mode="json")
    cfg["venue"].update(character_limit=600, verified_by_human=True)
    cfg["openreview"].update(
        forum_id="paper01",
        targets={
            "general": {
                "note_type": "Rebuttal",
                "invitation": "Example/2026/-/Rebuttal",
                "content_field": "rebuttal",
                "signatures": ["Example/Authors"],
                "readers": ["Example"],
                "writers": ["Example/Authors"],
            }
        },
    )
    (p.workspace.root / "config.yaml").write_text(yaml.safe_dump(cfg))


@pytest.fixture
def ready_draft(golden, monkeypatch):
    p = golden
    monkeypatch.setenv(
        "OPENREVIEW_PUBLISHER_TOKEN", "OFFLINE_SENTINEL_NOT_A_CREDENTIAL"
    )
    configure_test_rebuttal_target(p)
    entry = fetch(p, LocalJsonReviewSource(FIX / "reviews.json"))
    triage = yaml.safe_load((FIX / "triage.yaml").read_text())
    triage["snapshot_id"] = entry["snapshot_id"]
    reviews = Reviews(p)
    for issue in reviews.triage(
        TriageProposal.model_validate(triage), "agent:test", "fixture"
    ):
        reviews.confirm(issue.id, issue.version, "human:test", "fixture")
    build = compile_paper(p, Intent("human:test", "fixture"))
    data = json.loads((FIX / "draft.json").read_text())
    data.update(
        pdf_hash=build.pdf_sha256,
        no_evidence_reason="We have not measured scaling at larger input sizes.",
    )
    Responses(p).register(DraftInput.model_validate(data), 0, "author", "fixture")
    return p


@pytest.fixture
def reviewed(ready_draft):
    p = ready_draft
    review = cli(p, "draft", "review", "general", "--start-version", "1")
    assert review["passed"] and review["rounds"] == 2
    return p


def cli(p, *args, code=0):
    result = CliRunner().invoke(
        app, ["--project-dir", str(p.workspace.project_dir), "--json", *args]
    )
    assert result.exit_code == code, (result.output, result.exception)
    return json.loads(result.output)


def approve(p):
    return cli(
        p,
        "approval",
        "create",
        "--block",
        "general",
        "--actor",
        "human:test",
        "--reason",
        "Reviewed exact draft and PDF",
    )["approval_id"]
