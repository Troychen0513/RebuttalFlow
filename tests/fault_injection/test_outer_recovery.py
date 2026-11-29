import json
import os
from pathlib import Path

import pytest
import yaml

from rebuttalflow.controller.responses import Responses
from rebuttalflow.controller.reviews import Reviews
from rebuttalflow.models.issue import TriageProposal
from rebuttalflow.models.response import DraftInput
from rebuttalflow.outer_loop.ingestion import LocalJsonReviewSource, fetch

FIX = Path(__file__).parents[1] / "fixtures/golden_rebuttal"


def test_interrupted_draft_materialization_replays_whole_batch(project, monkeypatch):
    entry = fetch(project, LocalJsonReviewSource(FIX / "reviews.json"))
    reviews = Reviews(project)
    items = yaml.safe_load((FIX / "triage.yaml").read_text())
    proposal = TriageProposal.model_validate(
        {**items, "snapshot_id": entry["snapshot_id"]}
    )
    reviews.triage(proposal, "agent:test", "Import")
    for item in proposal.issues:
        reviews.confirm(item.id, 1, "human:local", "Checked")
    replace = os.replace

    def fail(src, dst):
        if Path(dst).name == "general_response.md":
            raise OSError("injected crash before draft replacement")
        replace(src, dst)

    draft = DraftInput.model_validate_json((FIX / "draft.json").read_bytes())
    with monkeypatch.context() as m:
        m.setattr(os, "replace", fail)
        with pytest.raises(OSError, match="injected"):
            Responses(project).register(draft, 0, "agent:test", "First draft")
    log = project.workspace.log.read_bytes()
    assert json.loads(log.splitlines()[-1])["new_state"] == "register"
    project.rebuild()
    assert project.status()["issues"] == {"drafted": 5}
    assert (
        project.workspace.root / "drafts/general_response.md"
    ).read_text() == draft.text
    assert project.workspace.log.read_bytes() == log
    assert not list((project.workspace.root / "drafts").glob("*.tmp"))
