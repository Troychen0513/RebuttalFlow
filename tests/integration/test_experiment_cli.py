import json
import shutil
import subprocess
import time
from pathlib import Path

import yaml
from typer.testing import CliRunner

from rebuttalflow.cli.main import app


def test_offline_coding_repair_negative_digest_and_rebuild(lab):
    runner = CliRunner()

    def call(*args):
        r = runner.invoke(
            app,
            ["--project-dir", str(lab.project.workspace.project_dir), "--json", *args],
        )
        assert r.exit_code == 0, (r.output, r.exception)
        return json.loads(r.stdout)

    audit = ["--actor", "human:tester", "--reason", "offline integration"]
    script = "import os,json; from pathlib import Path; Path(os.environ['REBUTTAL_METRICS_PATH']).write_text(json.dumps({'gain':-0.3})); print(os.environ['CUDA_VISIBLE_DEVICES'])"
    lab.agent(
        f"Path('experiment.py').write_text({script!r} if ctx['role']=='repair' else 'def broken(:')\nprint(ctx['role'])"
    )
    spec = lab.path.parent / "spec.yaml"
    spec.write_text(yaml.safe_dump(lab.spec().model_dump(mode="json")))
    assert any(a["adapter"] == "mock" and a["available"] for a in call("agent", "list"))
    t = call("task", "create", "R2-W1", "--file", str(spec), *audit)
    assert call("task", "validate", "T1")["task_id"] == "T1"
    t = call("task", "approve", "T1", "--expected-version", str(t["version"]), *audit)
    d = call("task", "dispatch", "T1", "--expected-version", str(t["version"]), *audit)
    assert d["status"] == "succeeded" and d["diff_summary"] == ["experiment.py"]
    assert not (lab.repo / "experiment.py").exists()
    t = call("task", "show", "T1")
    r = call(
        "task",
        "run",
        "T1",
        "--with-repair",
        "--expected-version",
        str(t["version"]),
        *audit,
    )
    assert r["status"] == "succeeded" and r["protocol_hash"] == t["protocol_hash"]
    prior = r["auto_repair_record"]["previous_run"]
    failed = lab.path / "runs" / prior
    assert (
        json.loads((failed / "manifest.json").read_text())["failure_reason"]
        == "engineering_error"
    )
    assert "SyntaxError" in (failed / "stderr.log").read_text()
    archive = lab.path / "runs" / r["run_id"]
    assert (archive / "stdout.log").read_text().strip() == "0" and r["gpu_hours"] > 0
    assert json.loads((archive / "metrics.json").read_text()) == {"gain": -0.3}
    assert {x.name for x in archive.iterdir()} >= {
        "command.txt",
        "code.patch",
        "manifest.json",
        "stdout.log",
        "stderr.log",
        "metrics.json",
        "artifacts",
    }
    assert len(list((lab.path / "dispatches").iterdir())) == 2
    assert (lab.path / r["auto_repair_record"]["before_patch"]).read_text() != (
        lab.path / r["auto_repair_record"]["after_patch"]
    ).read_text()
    digest = call("digest")
    assert digest["runs"] == {prior: "failed", r["run_id"]: "succeeded"} and any(
        "Negative" in n for n in digest["notices"]
    )
    indexes = {p: p.read_bytes() for p in (lab.path / "state").glob("*.json")}
    artifacts = {
        p: p.read_bytes()
        for root in [archive, failed, lab.path / "dispatches"]
        for p in root.rglob("*")
        if p.is_file()
    }
    for path in indexes:
        path.unlink()
    call("state", "rebuild")
    assert all(p.read_bytes() == data for p, data in {**indexes, **artifacts}.items())


def test_concurrent_tasks_take_different_gpus_and_stop(lab):
    flow, u = lab.flow, lab.user
    lab.agent("Path('experiment.py').write_text('import time; time.sleep(30)')")
    children = []
    try:
        for i in [1, 2]:
            key = f"T{i}"
            flow.dispatch(lab.approve(key), u)
            t = flow.tasks.get(key)
            proc = subprocess.Popen(
                [
                    shutil.which("rebuttal")
                    or str(Path(__import__("sys").executable).with_name("rebuttal")),
                    "--project-dir",
                    str(lab.path.parent),
                    "--json",
                    "task",
                    "run",
                    key,
                    "--expected-version",
                    str(t.version),
                    "--actor",
                    u.actor,
                    "--reason",
                    u.reason,
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            children.append(proc)
            cutoff = time.monotonic() + 8
            while (
                time.monotonic() < cutoff
                and not (lab.path / f"state/gpu_{i - 1}.lock").exists()
                and proc.poll() is None
            ):
                time.sleep(0.025)
            assert (lab.path / f"state/gpu_{i - 1}.lock").is_file(), proc.poll()
        assert flow.tasks.get("T1").worktree_path != flow.tasks.get("T2").worktree_path
        for i, p in enumerate(children, 1):
            t = flow.tasks.get(f"T{i}")
            flow.tasks.stop(t, u)
            out, err = p.communicate(timeout=8)
            assert p.returncode == 1, (out, err)
            assert json.loads(out)["status"] == "aborted"
        assert not list((lab.path / "state").glob("gpu_*.lock"))
    finally:
        for proc in children:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=5)
