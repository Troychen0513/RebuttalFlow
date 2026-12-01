from pathlib import Path

import pytest

from rebuttalflow.cli.onboarding import setup


@pytest.mark.parametrize("client", ["codex", "claude", "cursor"])
def test_project_local_setup(tmp_path, client):
    info = setup(tmp_path, client, False)
    assert not list(tmp_path.iterdir())
    setup(tmp_path, client, True)
    setup(tmp_path, client, True)
    assert "rebuttal_brief" in Path(info["skill"]).read_text()
    path = Path(info["config"])
    path.write_text("unrelated")
    with pytest.raises(ValueError):
        setup(tmp_path, client, True)
    assert path.read_text() == "unrelated"
