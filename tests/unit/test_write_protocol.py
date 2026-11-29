import json
import os

from rebuttalflow.controller.issue_ctrl import Issues


def test_event_is_durable_before_snapshot_replace(
    project, issue_data, tmp_path, monkeypatch
):
    state = tmp_path / ".rebuttal/state"
    log, target = state / "events.jsonl", state / "issues.json"
    initial = target.read_bytes()
    fsync, replace = os.fsync, os.replace
    order = []

    def observe_sync(fd):
        inode = os.fstat(fd).st_ino
        if inode == log.stat().st_ino:
            assert json.loads(log.read_bytes())["entity_id"] == "R2-W1"
            order.append("event fsync")
        elif inode == state.stat().st_ino:
            order.append("directory fsync")
        else:
            (tmp,) = state.glob("issues.json.*.tmp")
            assert tmp.stat().st_ino == inode
            assert json.loads(tmp.read_bytes())["items"]["R2-W1"]["version"] == 1
            order.append("temp fsync")
        fsync(fd)

    def observe_replace(source, dest):
        assert dest == target and target.read_bytes() == initial
        order.append("replace")
        replace(source, dest)

    monkeypatch.setattr(os, "fsync", observe_sync)
    monkeypatch.setattr(os, "replace", observe_replace)
    Issues(project).create(issue_data, actor="test", reason="Durability test")
    assert order == ["event fsync", "temp fsync", "replace", "directory fsync"]


def test_independent_issue_versions_and_append_only_bytes(
    project, issues, issue_data, tmp_path
):
    log = tmp_path / ".rebuttal/state/events.jsonl"
    old_bytes = log.read_bytes()
    other = issues.create(
        {**issue_data, "id": "R3-Q1"}, actor="test", reason="Second issue"
    )
    issues.transition(
        "R2-W1", "triaged", expected_version=1, actor="test", reason="Reviewed"
    )
    assert log.read_bytes().startswith(old_bytes)
    project.rebuild()
    assert issues.show("R3-Q1") == other and other.version == 1
    assert issues.show("R2-W1").version == 2
