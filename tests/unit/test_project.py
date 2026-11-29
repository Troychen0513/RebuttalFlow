import json

import pytest
import yaml
from filelock import FileLock

from rebuttalflow.controller.project import Project, StateError


def test_init_is_non_destructive(tmp_path):
    project = Project(tmp_path)
    project.init(dry_run=True)
    assert not list(tmp_path.iterdir())
    with pytest.raises(StateError, match="init"):
        project.status()
    project.init()
    project.validate_config()
    workspace = tmp_path / ".rebuttal"
    for directory in (
        "raw_reviews",
        "issues",
        "tasks",
        "runs",
        "evidence",
        "claims",
        "results",
        "drafts",
        "audits",
        "approvals",
        "reports",
    ):
        assert (workspace / directory).is_dir()
    log = workspace / "state/events.jsonl"
    log.write_bytes(b"existing history")
    with pytest.raises(StateError):
        project.init()
    assert log.read_bytes() == b"existing history"


@pytest.mark.parametrize(
    "key,value",
    [
        ("code_root", "missing"),
        ("paper_root", "missing"),
        ("main_tex", "missing.tex"),
        ("worktree_root", "a_file"),
    ],
)
def test_config_path_validation(project, tmp_path, key, value):
    path = tmp_path / ".rebuttal/config.yaml"
    (tmp_path / "a_file").touch()
    cfg = yaml.safe_load(path.read_text())
    cfg["paths"][key] = value
    path.write_text(yaml.safe_dump(cfg))
    with pytest.raises(StateError) as err:
        project.validate_config()
    assert key in str(err.value) and err.value.exit_code == 2


def test_lock_timeout(project, tmp_path):
    with FileLock(tmp_path / ".rebuttal/state/.lock"), pytest.raises(StateError) as err:
        project.rebuild()
    assert err.value.code == "lock_timeout" and err.value.exit_code == 3


def test_invalid_config_does_not_disclose_credentials(project, tmp_path):
    path = tmp_path / ".rebuttal/config.yaml"
    path.write_text("project_name: paper\nopenreview:\n  token: secret_value\n")
    with pytest.raises(StateError) as err:
        project.validate_config()
    assert "openreview.token" in err.value.path and "secret_value" not in str(err.value)
    path.write_bytes(b"openreview: [\n")
    with pytest.raises(StateError) as err:
        project.validate_config()
    assert err.value.code == "invalid_yaml"


def test_preview_does_not_create_missing_runtime_lock(project, tmp_path):
    path = tmp_path / ".rebuttal/state/.lock"
    path.unlink()
    with pytest.raises(StateError, match="Dry-run"):
        project.rebuild(dry_run=True)
    assert not path.exists()


def test_replay_all_snapshots(project, issues, tmp_path):
    issues.transition(
        "R2-W1", "blocked", expected_version=1, actor="planner", reason="Unclear"
    )
    state = tmp_path / ".rebuttal/state"
    before = {p: p.read_bytes() for p in state.glob("*.json")}
    assert len(before) == 4
    for path in before:
        path.unlink()
    project.rebuild(dry_run=True)
    assert not list(state.glob("*.json"))
    project.rebuild()
    assert before == {p: p.read_bytes() for p in before}


@pytest.mark.parametrize("tail", [b'{"event_id":', b"\xff\n", b"{}\n", b"\n", b"{}"])
def test_corrupt_log_fails_closed(project, issues, tmp_path, tail):
    state = tmp_path / ".rebuttal/state"
    log = state / "events.jsonl"
    with log.open("ab") as out:
        out.write(tail)
    before = {p: p.read_bytes() for p in state.glob("*") if p.name != ".lock"}
    with pytest.raises(StateError) as err:
        project.rebuild()
    assert err.value.code == "corrupt_log" and "2" in str(err.value)
    with pytest.raises(StateError):
        issues.transition(
            "R2-W1", "triaged", expected_version=1, actor="test", reason="fail"
        )
    assert before == {p: p.read_bytes() for p in before}


def test_duplicate_event_and_missing_log_never_replaced(project, issues, tmp_path):
    log = tmp_path / ".rebuttal/state/events.jsonl"
    raw = log.read_bytes()
    with log.open("ab") as out:
        out.write(raw)
    with pytest.raises(StateError, match="duplicate"):
        project.rebuild()
    log.unlink()
    with pytest.raises(StateError):
        project.rebuild()
    assert not log.exists()


@pytest.mark.parametrize(
    "field,value",
    [
        ("entity_id", "other"),
        ("action", "update"),
        ("old_state", "triaged"),
        ("new_state", "submitted"),
    ],
)
def test_inconsistent_event_is_not_replayed(project, issues, tmp_path, field, value):
    log = tmp_path / ".rebuttal/state/events.jsonl"
    event = json.loads(log.read_text())
    event[field] = value
    log.write_text(json.dumps(event) + "\n")
    with pytest.raises(StateError) as err:
        project.rebuild()
    assert err.value.code == "corrupt_log"
