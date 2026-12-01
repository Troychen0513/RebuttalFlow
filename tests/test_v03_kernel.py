from concurrent.futures import ThreadPoolExecutor

import pytest
from typer.testing import CliRunner

from rebuttalflow.cli.main import app
from rebuttalflow.controller.project import Project
from rebuttalflow.state.errors import StateError


def test_init_replay_and_upgrade(tmp_path):
    root = tmp_path
    (root / "paper.pdf").write_bytes(b"%PDF-1.4\nfrozen")
    (root / "reviews.md").write_text("# R1\nRating: 5/10\nConfidence: 4\nWhy?\n")
    runner = CliRunner()
    args = ["--project-dir", str(root)]
    r = runner.invoke(
        app,
        [
            *args,
            "init",
            str(root / "reviews.md"),
            "--pdf",
            "paper.pdf",
            "--venue",
            "iclr",
        ],
    )
    assert r.exit_code == 0, r.output
    p = Project(root)
    state = p.read()
    assert (
        state.review.reviewers[0].rating == 5
        and state.review.reviewers[0].confidence == 4
    )
    assert p.config().frozen_pdf_path == "paper.pdf"
    snap = p.workspace.state / "snapshot.json"
    before, history = snap.read_bytes(), p.workspace.log.read_bytes()
    snap.write_text("{")
    assert runner.invoke(app, [*args, "state", "rebuild"]).exit_code == 0
    p.rebuild()
    assert snap.read_bytes() == before and p.workspace.log.read_bytes() == history
    assert list(p.workspace.state.glob("*.json")) == [snap]
    (p.workspace.root / "config.yaml").write_text("schema_version: '1.0'\n")
    with pytest.raises(StateError, match="v0.2"):
        p.rebuild()
    assert p.workspace.log.read_bytes() == history


def test_concurrent_init_and_log_corruption(tmp_path):
    def run(_):
        try:
            Project(tmp_path).init()
        except (StateError, FileExistsError, FileNotFoundError):
            return False
        return True

    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(run, range(4))) == 1
    p = Project(tmp_path)
    with p.workspace.log.open("ab") as out:
        out.write(b"{")
    before = p.workspace.log.read_bytes()
    with pytest.raises(StateError, match="Incomplete"):
        p.rebuild()
    assert p.workspace.log.read_bytes() == before
