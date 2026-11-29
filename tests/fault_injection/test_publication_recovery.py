from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from publish_support import approve, cli

from rebuttalflow.controller.approval_ctrl import Approvals
from rebuttalflow.controller.project import StateError
from rebuttalflow.outer_loop.linters import check
from rebuttalflow.publisher.verifier import submit


@pytest.mark.parametrize(
    "fault",
    ["timeout", "missing_note", "existing_note", "different_text", "different_readers"],
)
def test_fi08_uncertain_never_resends(reviewed, fault):
    p = reviewed
    aid = approve(p)
    attempts = []

    def post(payload):
        attempts.append(payload)
        if fault == "timeout":
            raise TimeoutError("ambiguous")
        if fault == "existing_note":
            return {"note": {"id": "comment1"}}
        if fault == "different_text":
            return {
                "note": {
                    **payload["note"],
                    "id": "new",
                    "content": {"rebuttal": {"value": "Different text"}},
                }
            }
        if fault == "different_readers":
            return {"note": {**payload["note"], "id": "new", "readers": ["everyone"]}}
        return {"id": "edit-only"}

    for _ in range(2):
        with pytest.raises(StateError):
            submit(Approvals(p, check), aid, post)
    assert len(attempts) == 1
    with pytest.raises(StateError, match="uncertain"):
        Approvals(p, check).create("general", "human:test", "try again", 10)
    with p.session() as s:
        assert not s.approvals.items[aid].used
        assert all(i.status == "needs_human_review" for i in s.issues.items.values())


@pytest.mark.parametrize("artifact", ["draft", "pdf"])
def test_fi09_byte_change_invalidates(reviewed, artifact):
    p = reviewed
    aid = approve(p)
    with p.session() as s:
        path = p.workspace.root / (
            s.outer.drafts["general"].draft_path
            if artifact == "draft"
            else f"paper/{s.research.builds[-1].build_id}/paper.pdf"
        )
    path.write_bytes(path.read_bytes() + b" ")
    before = p.workspace.log.read_bytes()
    cli(p, "submit", "--dry-run", "--approval", aid, code=5)
    assert before == p.workspace.log.read_bytes()
    with pytest.raises(StateError):
        submit(Approvals(p, check), aid, lambda _: pytest.fail("transport called"))
    with p.session() as s:
        assert s.approvals.items[aid].status == "invalidated"
        assert all(i.status == "drafted" for i in s.issues.items.values())


def test_fi08_crash_after_reservation_survives_rebuild(reviewed):
    p = reviewed
    aid = approve(p)

    def crash(_):
        raise SystemExit(73)

    with pytest.raises(SystemExit):
        submit(Approvals(p, check), aid, crash)
    p.rebuild()
    with p.session() as s:
        assert s.approvals.items[aid].status == "reserved"
        assert all(i.status == "needs_human_review" for i in s.issues.items.values())
    with pytest.raises(StateError, match="reserved"):
        submit(Approvals(p, check), aid, lambda _: pytest.fail("duplicate"))


def test_fi08_racing_submits_only_call_transport_once(reviewed):
    p = reviewed
    aid = approve(p)
    gate = Barrier(2)
    sent = []

    def post(payload):
        sent.append(payload)
        return {"note": {"id": "new-note"}}

    def run():
        gate.wait(timeout=5)
        try:
            return submit(Approvals(p, check), aid, post)["note_id"]
        except StateError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(run) for _ in range(2)]
        assert sorted(f.result() for f in futures) == ["approval_blocked", "new-note"]
    assert len(sent) == 1
