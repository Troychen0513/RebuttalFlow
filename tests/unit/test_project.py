import pytest
from filelock import FileLock

from rebuttalflow.controller.project import StateError


def test_lock_and_non_destructive_init(project):
    ws = project.workspace
    with FileLock(ws.state / ".lock"), pytest.raises(StateError, match="Lock"):
        project.rebuild()
    before = ws.log.read_bytes()
    with pytest.raises(StateError, match="already exists"):
        project.init()
    assert ws.log.read_bytes() == before
