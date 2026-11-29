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


def test_fetch_rebuild_restores_suggestion_without_changing_verified_rules(
    project, monkeypatch
):
    cfg = project.validate_config()
    cfg.venue.character_limit = 333
    cfg.venue.verified_by_human = True
    (project.workspace.root / "config.yaml").write_text(
        yaml.safe_dump(cfg.model_dump(mode="json"))
    )
    from rebuttalflow.controller import project as project_module

    with monkeypatch.context() as m:

        def crash(*args):
            raise OSError("post-append fetch failure")

        m.setattr(project_module, "materialize", crash)
        with pytest.raises(OSError, match="post-append"):
            fetch(project, LocalJsonReviewSource(FIX / "reviews.json"))
    before = project.workspace.log.read_bytes()
    project.rebuild()
    restored = project.validate_config()
    assert restored.venue == cfg.venue
    assert (
        restored.venue_suggestion and restored.venue_suggestion.character_limit == 600
    )
    assert project.workspace.log.read_bytes() == before
    # Response snapshots are derivable even when the separate human config needs repair.
    cfgfile = project.workspace.root / "config.yaml"
    cfgfile.write_text("venue: [")
    (project.workspace.state / "outer.json").unlink()
    project.rebuild()
    assert (
        project.workspace.state / "outer.json"
    ).is_file() and cfgfile.read_text() == "venue: ["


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
