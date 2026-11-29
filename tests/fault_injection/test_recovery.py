import json
import multiprocessing as mp
import os
from unittest.mock import patch

from rebuttalflow.controller.issue_ctrl import Issues
from rebuttalflow.controller.project import Project, StateError


def _crash_before_replace(root):
    # Kill the process with the event and temp file flushed, still owning the lock.
    with patch(
        "rebuttalflow.state.atomic_io.os.replace", side_effect=lambda *_: os._exit(74)
    ):
        Issues(Project(root)).transition(
            "R2-W1",
            "triaged",
            expected_version=1,
            actor="agent:planner",
            reason="Crash fixture",
        )


def test_fi02_crash_after_append_before_replace(project, issues, tmp_path):
    state = tmp_path / ".rebuttal/state"
    old = (state / "issues.json").read_bytes()
    proc = mp.get_context("spawn").Process(
        target=_crash_before_replace, args=(tmp_path,)
    )
    proc.start()
    proc.join(15)
    assert proc.exitcode == 74
    assert (state / "issues.json").read_bytes() == old
    assert list(state.glob("*.tmp"))
    audit = (state / "events.jsonl").read_bytes()
    assert len(audit.splitlines()) == 2
    assert json.loads(audit.splitlines()[-1])["new_state"] == "triaged"
    project.rebuild()
    assert issues.show("R2-W1").version == 2
    assert issues.show("R2-W1").status == "triaged"
    assert (state / "events.jsonl").read_bytes() == audit
    assert not list(state.glob("*.tmp"))


def _race(root, barrier, results, status):
    ctrl = Issues(Project(root))
    version = ctrl.show("R2-W1").version
    barrier.wait(timeout=10)
    try:
        ctrl.transition(
            "R2-W1", status, expected_version=version, reason="Race", actor=status
        )
    except StateError as err:
        results.put((status, err.code))
    else:
        results.put((status, "ok"))


def test_fi03_concurrent_updates_on_one_version(issues, tmp_path):
    ctx = mp.get_context("spawn")
    barrier, results = ctx.Barrier(2), ctx.Queue()
    procs = [
        ctx.Process(target=_race, args=(tmp_path, barrier, results, status))
        for status in ("triaged", "blocked")
    ]
    for proc in procs:
        proc.start()
    for proc in procs:
        proc.join(15)
        assert proc.exitcode == 0
    outcomes = dict(results.get(timeout=2) for _ in procs)
    winner = issues.show("R2-W1")
    assert sorted(outcomes.values()) == ["ok", "version_conflict"]
    assert outcomes[winner.status] == "ok" and winner.version == 2
    log = (tmp_path / ".rebuttal/state/events.jsonl").read_text().splitlines()
    assert len(log) == 2 and json.loads(log[-1])["actor"] == winner.status
