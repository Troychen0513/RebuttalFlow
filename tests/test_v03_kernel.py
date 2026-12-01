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


@pytest.mark.parametrize(
    "failure",
    ["absent", "empty", "malformed", "sequence", "duplicate", "field", "repeat_review"],
)
def test_replay_fails_closed(project, failure):
    import json

    log = project.workspace.log
    line = log.read_bytes()
    record = json.loads(line)
    if failure == "absent":
        log.unlink()
    elif failure == "empty":
        log.write_bytes(b"")
    elif failure == "malformed":
        log.write_bytes(b"null\n")
    elif failure == "duplicate":
        log.write_bytes(line + line)
    elif failure == "field":
        del record["schema_version"]
        log.write_text(json.dumps(record) + "\n")
    elif failure == "sequence":
        record["sequence"] = 9
        log.write_text(json.dumps(record) + "\n")
    else:
        record.update(
            event_id="second",
            sequence=2,
            action="replace_reviews",
            changes={
                "review": {
                    "source": "fake",
                    "fetched_at": record["at"],
                    "reviewers": [],
                }
            },
        )
        log.write_bytes(line + (json.dumps(record) + "\n").encode())
    before = log.read_bytes() if log.exists() else None
    with pytest.raises(StateError):
        project.rebuild()
    assert (log.read_bytes() if log.exists() else None) == before


def test_invalid_yaml_diagnostic_and_paths(project, tmp_path):
    path = project.workspace.root / "config.yaml"
    path.write_text("empty: [\n")
    with pytest.raises(StateError) as err:
        project.read()
    assert err.value.diagnostic()["code"] == "invalid_yaml"
    path.write_text(
        "schema_version: '2.0'\nproject_name: demo\nsecret: do_not_print_it\n"
    )
    with pytest.raises(StateError) as err:
        project.read()
    assert err.value.code == "invalid_schema" and "do_not_print_it" not in str(
        err.value
    )
    with pytest.raises(ValueError):
        project.source(str(path))


def test_symlink_projection_not_followed(project, tmp_path):
    path = project.workspace.state / "snapshot.json"
    other = tmp_path / "do_not_touch"
    other.write_text("sentinel")
    path.unlink()
    path.symlink_to(other)
    with pytest.raises(ValueError, match="Symlink"):
        project.rebuild()
    assert other.read_text() == "sentinel"
