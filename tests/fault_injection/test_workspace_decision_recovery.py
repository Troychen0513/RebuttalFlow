import json

import pytest
from publish_support import approve, cli

from rebuttalflow.controller.domain import Domain
from rebuttalflow.controller.responses import Responses
from rebuttalflow.models.response import DraftInput
from rebuttalflow.state.snapshot import replay


def test_committed_byom_recovers_revocation_without_touching_history(
    reviewed, monkeypatch
):
    p = reviewed
    aid = approve(p)
    before = p.workspace.log.read_bytes()
    root = p.workspace.root
    cached = (root / "approvals" / (aid + ".json")).read_bytes()
    with monkeypatch.context() as fault:

        def crash(*args):
            raise OSError("after append, before materialization")

        fault.setattr(p, "_domain_files", crash)
        with pytest.raises(OSError, match="after append"):
            Domain(p).propose(
                "manuscript_change",
                {
                    "change_id": "M1",
                    "issue_ids": ["R1-W1"],
                    "summary": "Overleaf edit",
                    "source_mode": "manual_note",
                },
                0,
                "agent:a",
                "sync",
            )
    assert (root / "approvals" / (aid + ".json")).read_bytes() == cached
    committed = p.workspace.log.read_bytes()
    assert (
        committed.startswith(before)
        and len(committed.splitlines()) == len(before.splitlines()) + 1
    )
    cli(p, "state", "rebuild")
    assert p.workspace.log.read_bytes() == committed
    s = replay(p.workspace.log)
    assert not s.outer.audit and not s.outer.drafts["general"].audit_passed
    assert s.approvals.items[aid].status == "invalidated"
    assert (
        json.loads((root / "approvals" / (aid + ".json")).read_bytes())["status"]
        == "invalidated"
    )
    assert ("approval", aid, "manuscript_changed") in {
        (i.entity_type, i.entity_id, i.reason) for i in Domain(p).stale().items
    }
    d = s.outer.drafts["general"]
    proposal = DraftInput.model_validate(
        {
            **d.model_dump(include=set(DraftInput.model_fields)),
            "issue_versions": {k: s.get_issue(k).version for k in d.issue_ids},
            "text": d.text + " Revised.",
        }
    )
    Responses(p).register(proposal, d.version, "agent:w", "Revise after edit")
    rows = {(i.entity_type, i.entity_id, i.reason) for i in Domain(p).stale().items}
    assert ("approval", aid, "draft_modified") in rows
    assert any(t == "critic" and reason == "draft_modified" for t, k, reason in rows)
