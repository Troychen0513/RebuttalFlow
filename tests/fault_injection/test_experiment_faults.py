import json
import subprocess
import time
from pathlib import Path

import pytest

from rebuttalflow.controller.project import StateError


def child_script(pidfile):
    child = "import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); time.sleep(60)"
    return f"import subprocess,sys,time\nfrom pathlib import Path\np=subprocess.Popen([sys.executable,'-c',{child!r}]);Path({str(pidfile)!r}).write_text(str(p.pid)); time.sleep(60)"


def assert_gone(pidfile):
    pid = int(pidfile.read_text())
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        proc = subprocess.run(
            ["ps", "-o", "stat=", "-p", str(pid)],
            capture_output=True,
            text=True,
            check=False,
        )
        if not proc.stdout.strip() or proc.stdout.strip().startswith("Z"):
            return
        time.sleep(0.02)
    pytest.fail(f"descendant {pid} survived the process-group timeout")


def test_fi04_reclaim_dead_lease_and_audit(lab):
    flow, u = lab.flow, lab.user
    t = lab.approve()
    dead = subprocess.Popen(["true"])
    dead.wait()
    lease = lab.path / "state/gpu_0.lock"
    lease.write_text(
        json.dumps(
            {
                "pid": dead.pid,
                "run_id": "abandoned",
                "acquired_at": "2025-01-01T00:00:00Z",
            }
        )
    )
    flow.dispatch(t, u)
    r = flow.run(flow.tasks.get("T1"), u)
    assert r.status == "succeeded" and r.gpu_allocation[0]["id"] == 0
    assert not lease.exists()
    events = [
        json.loads(line)
        for line in (lab.path / "state/events.jsonl").read_text().splitlines()
    ]
    audit = next(e for e in events if e["payload"].get("operation") == "reclaim")
    assert (
        audit["actor"] == "scheduler"
        and "abandoned" in audit["reason"]
        and str(dead.pid) in audit["reason"]
    )


@pytest.mark.parametrize("mode", ["timeout", "oom"])
def test_fi06_runner_timeout_and_oom(lab, tmp_path, mode):
    flow, u = lab.flow, lab.user
    pidfile = tmp_path / "child.pid"
    script = (
        child_script(pidfile)
        if mode == "timeout"
        else "import sys; sys.exit('CUDA out of memory')"
    )
    lab.agent(f"Path('experiment.py').write_text({script!r})")
    t = lab.approve(max_wall_time_minutes=0.05)
    flow.dispatch(t, u)
    r = flow.run(flow.tasks.get("T1"), u, with_repair=True)
    assert r.failure_reason == ("timed_out" if mode == "timeout" else "oom")
    if mode == "timeout":
        assert_gone(pidfile)
    assert len(list((lab.path / "runs").iterdir())) == 1
    assert not list((lab.path / "state").glob("gpu_*.lock"))
    assert flow.tasks.disk_spec(t).protocol.fixed_variables == ["batch_size=8"]
    assert (lab.path / f"runs/{r.run_id}/manifest.json").is_file()


@pytest.mark.parametrize("mode", ["spec", "sensitive"])
def test_fi07_locked_spec_or_sensitive_diff(lab, mode):
    flow, u = lab.flow, lab.user
    t = lab.approve()
    record = flow.dispatch(t, u)
    if mode == "spec":
        p = lab.path / "tasks/T1/task_spec.yaml"
        p.write_text(p.read_text().replace("batch_size=8", "batch_size=4"))
    else:
        (Path(record.working_dir) / "model.py").write_text("batch_size=4\n")
    with pytest.raises(StateError) as err:
        flow.run(flow.tasks.get("T1"), u)
    assert err.value.exit_code == 5
    assert flow.tasks.get("T1").status == "needs_human_review"
    assert not list((lab.path / "runs").iterdir())
    assert list((lab.path / "tasks/T1/guards").glob("*/violations.txt"))


@pytest.mark.parametrize("mode", ["secrets", "hang", "sensitive", "disallowed"])
def test_fi10_external_agent_is_scrubbed_timed_and_guarded(
    lab, mode, tmp_path, monkeypatch
):
    flow, u = lab.flow, lab.user
    pidfile = tmp_path / "agent-child.pid"
    monkeypatch.setenv("OPENREVIEW_PASSWORD", "test-only-marker")
    monkeypatch.setenv("GITHUB_TOKEN", "test-only-marker")
    if mode == "secrets":
        lab.agent(
            "print({k:v for k,v in os.environ.items() if k.startswith('OPENREVIEW_') or k=='GITHUB_TOKEN'}); Path('experiment.py').touch()"
        )
    elif mode == "hang":
        flow.cfg.agents.timeout_seconds = 3
        lab.agent(child_script(pidfile))
    else:
        name = "model.py" if mode == "sensitive" else "outside.txt"
        lab.agent(f"Path({name!r}).write_text('unauthorized change')")
    record = flow.dispatch(lab.approve(), u)
    archive = lab.path / "dispatches" / record.dispatch_id
    assert (
        json.loads((archive / "manifest.json").read_text())["status"] == record.status
    )
    if mode == "secrets":
        assert (archive / "stdout.log").read_text().strip() == "{}"
        assert record.status == "succeeded"
    elif mode == "hang":
        assert record.status == "timed_out"
        assert_gone(pidfile)
    else:
        assert record.status == "rejected_by_guard" and name in record.guard_violations
        assert "unauthorized change" in (archive / "after.patch").read_text()
        assert flow.tasks.get("T1").status == "needs_human_review"
