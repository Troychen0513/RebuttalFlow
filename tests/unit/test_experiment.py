import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from rebuttalflow.adapters.agents import ClaudeCodeAdapter, CodexAdapter, executable
from rebuttalflow.adapters.process import environment
from rebuttalflow.controller.project import StateError
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.inner_loop.digest import morning_digest
from rebuttalflow.inner_loop.protocol import inspect, validate_paths
from rebuttalflow.inner_loop.runner import prepare
from rebuttalflow.orchestrator.dispatcher import agent_list


def test_adapter_contracts(lab, tmp_path, monkeypatch):
    bundle = tmp_path / "prompt"
    bundle.write_text("coding context")
    claude = ClaudeCodeAdapter()
    codex = CodexAdapter()
    assert "--print" in claude.arguments(bundle)
    assert "coding context" not in claude.arguments(bundle)
    assert claude.stdin_path(bundle) == bundle
    assert codex.arguments(bundle) == [
        "exec",
        "--skip-git-repo-check",
        "--sandbox",
        "workspace-write",
        "--ephemeral",
        "-",
    ]
    assert codex.stdin_path(bundle) == bundle
    cfg = lab.cfg.agents
    for name in (
        "OPENREVIEW_PASSWORD",
        "GITHUB_TOKEN",
        "GH_TOKEN",
        "ANTHROPIC_API_KEY",
        "PRIVATE_X",
    ):
        monkeypatch.setenv(name, "private")
    env = environment(
        tmp_path,
        ["PRIVATE", "ANTHROPIC"],
        (
            "GITHUB_TOKEN",
            "GH_TOKEN",
            "OPENREVIEW_PASSWORD",
            "ANTHROPIC_API_KEY",
            "PRIVATE_X",
        ),
    )
    assert "private" not in env.values()
    assert env["HOME"] == str(tmp_path)
    assert executable(cfg, "mock", lab.repo) == cfg.binaries["mock"]
    cfg.allowed_binaries.clear()
    with pytest.raises(ValueError, match="allowlisted"):
        executable(cfg, "mock", lab.repo)
    assert not next(a for a in agent_list(lab.cfg, lab.repo) if a["adapter"] == "mock")[
        "available"
    ]


@pytest.mark.parametrize("mode", ["bound", "repair_guard", "oom", "post_run"])
def test_failures_never_buy_unbounded_or_semantic_retries(lab, mode):
    flow, u = lab.flow, lab.user
    script = {
        "oom": "import sys; sys.exit('CUDA out of memory')",
        "post_run": "from pathlib import Path; Path('model.py').write_text('changed evaluation')",
    }.get(mode, "def nope(:")
    agent = f"Path('experiment.py').write_text({script!r})"
    if mode == "repair_guard":
        agent += "\nif ctx['role']=='repair': Path('model.py').write_text('forbidden')"
    lab.agent(agent)
    flow.dispatch(lab.approve(), u)
    run = flow.run(flow.tasks.get("T1"), u, with_repair=True)
    assert flow.tasks.get("T1").status == "needs_human_review"
    with lab.project.session() as state:
        assert len(state.runs.items) == (2 if mode == "bound" else 1)
        assert len(state.dispatches.items) == (
            2 if mode in {"bound", "repair_guard"} else 1
        )
        if mode == "repair_guard":
            assert list(state.dispatches.items.values())[-1].guard_violations == [
                "model.py"
            ]
    assert run.failure_reason == {"oom": "oom", "post_run": "post_run_guard"}.get(
        mode, "engineering_error"
    )
    assert not list((lab.path / "state").glob("gpu_*.lock"))


def test_human_gate_and_generated_draft(lab):
    flow, u = lab.flow, lab.user
    draft = flow.tasks.create("R2-W1", None, u)
    assert draft.task_id in (lab.path / "state/issues.json").read_text()
    with pytest.raises(StateError, match="placeholders"):
        flow.validate(draft)
    t = flow.tasks.create("R2-W1", lab.spec(), u)
    before = (lab.path / "state/events.jsonl").read_bytes()
    with pytest.raises(StateError, match="human"):
        flow.approve(t, Intent("agent:worker", "Not human"))
    assert before == (lab.path / "state/events.jsonl").read_bytes()


def test_recover_an_interrupted_reservation_without_overbooking(lab):
    flow, u = lab.flow, lab.user
    flow.cfg.resources.max_gpu_hours = 0.001
    flow.cfg.resources.allowed_gpu_ids = [0, 1]
    for key in ["T1", "T2"]:
        flow.dispatch(lab.approve(key), u)
    t = flow.tasks.get("T1")
    tree = flow.tree(t)
    manifest = prepare(t, flow.cfg, tree, inspect(tree, t, []), None)
    run = flow.runs.start(
        flow.tasks.queue(t, u), manifest, flow.probe.devices(), flow.cfg.resources, u
    )
    assert run.reserved_seconds == pytest.approx(3.6)
    with pytest.raises(StateError, match="GPU-hours"):
        flow.run(flow.tasks.get("T2"), u)
    lease = lab.path / "state/gpu_0.lock"
    dead = subprocess.Popen(["true"])
    dead.wait()
    lease.write_text(json.dumps({**json.loads(lease.read_text()), "pid": dead.pid}))
    # The controller, not the probe, reconciles the orphan and charges its elapsed lease.
    flow.cfg.resources.max_gpu_hours = 0.1
    next_run = flow.run(flow.tasks.get("T2"), u)
    assert next_run.status == "succeeded" and not lease.exists()
    assert flow.tasks.get("T1").status == "needs_human_review"
    original = json.loads((lab.path / f"runs/{run.run_id}/manifest.json").read_text())
    assert (
        original["status"] == "aborted" and original["failure_reason"] == "lost_worker"
    )


def test_current_resource_budget_applies_to_existing_controller(lab):
    flow, u = lab.flow, lab.user
    flow.dispatch(lab.approve(), u)
    lab.cfg.resources.max_gpu_hours = 0
    lab.config()
    with pytest.raises(StateError, match="GPU-hours"):
        flow.run(flow.tasks.get("T1"), u)
    assert flow.tasks.get("T1").status == "queued"
    with lab.project.session() as s:
        assert not s.runs.items


def test_start_snapshot_failure_retains_recoverable_gpu_reservation(lab, monkeypatch):
    from rebuttalflow.controller import project as project_module

    flow, u = lab.flow, lab.user
    for key in ("T1", "T2"):
        flow.dispatch(lab.approve(key), u)
    t = flow.tasks.get("T1")
    tree = flow.tree(t)
    run = prepare(t, flow.cfg, tree, inspect(tree, t, []), None)
    t = flow.tasks.queue(t, u)
    with monkeypatch.context() as m:

        def crash(*args):
            raise OSError("post-append snapshot failure")

        m.setattr(project_module, "write_snapshot", crash)
        with pytest.raises(OSError, match="post-append"):
            flow.runs.start(t, run, flow.probe.devices(), flow.cfg.resources, u)
    lab.project.rebuild()
    lease = lab.path / "state/gpu_0.lock"
    assert json.loads(lease.read_bytes())["run_id"] == run.run_id
    # Simulate the owner exiting, without launching another experiment for T1.
    from rebuttalflow.controller.run_ctrl import Lease

    monkeypatch.setattr(Lease, "live", lambda self: False)
    assert flow.run(flow.tasks.get("T2"), u).status == "succeeded"
    assert flow.tasks.get("T1").status == "needs_human_review"


def test_controller_validation_and_dry_run(lab):
    flow, user = lab.flow, lab.user
    tasks = flow.tasks
    dry = Intent(user.actor, user.reason, True)
    with pytest.raises(StateError):
        Intent("", "")
    preview = tasks.create("R2-W1", lab.spec(), dry)
    with pytest.raises(StateError, match="Unknown task"):
        tasks.get(preview.task_id)
    t = tasks.create("R2-W1", lab.spec(), user)
    with pytest.raises(StateError):
        tasks.create("R2-W1", lab.spec(), user)
    with pytest.raises(StateError):
        tasks.get("T1", 9)
    for action in [flow.dispatch, flow.run, tasks.stop]:
        with pytest.raises(StateError):
            action(t, user)
    assert flow.approve(t, dry).status == "protocol_locked"
    t = flow.approve(t, user)
    paths = {p for p in lab.path.rglob("*")}
    for action in [flow.dispatch, flow.run]:
        assert action(t, dry)["dry_run"]
    morning_digest(lab.project, dry=True)
    assert paths == set(lab.path.rglob("*"))
    with pytest.raises(StateError):
        flow.approve(t, user)
    with pytest.raises(StateError):
        tasks.revise(t, lab.spec(), user)
    with pytest.raises(StateError):
        validate_paths(t, ["../unsafe"])


def test_manual_guard_revision_and_rebuild(lab):
    flow, u = lab.flow, lab.user
    t = lab.approve()
    flow.cfg.agents.default_adapter = "manual"
    d = flow.dispatch(t, u)
    assert (
        d.adapter == "manual"
        and d.exit_code is None
        and not Path(d.expected_output_path).exists()
    )
    t = flow.tasks.get("T1")
    specfile = lab.path / "tasks/T1/task_spec.yaml"
    specfile.write_text(specfile.read_text().replace("batch_size=8", "batch_size=2"))
    with pytest.raises(StateError, match="protocol"):
        flow.validate(t)
    with pytest.raises(StateError, match="protocol"):
        flow.run(t, u)
    old = (specfile.parent / "protocol_v1.yaml").read_bytes()
    t = flow.tasks.get("T1")
    assert t.status == "needs_human_review"
    v2 = lab.spec().model_copy(
        update={"protocol_version": 2, "objective": "new objective"}
    )
    draft = flow.tasks.revise(t, v2, u)
    new = flow.approve(draft, u)
    assert new.protocol_hash != t.protocol_hash
    assert u.reason in (specfile.parent / "changelog.md").read_text()
    assert (specfile.parent / "protocol_v1.yaml").read_bytes() == old
    index = lab.path / "state/dispatches.json"
    index.unlink()
    lab.project.rebuild()
    assert d.dispatch_id in json.loads(index.read_text())["items"]


def test_untracked_ignored_committed_sensitive_and_worktree_identity(lab):
    flow = lab.flow
    t = lab.approve()
    tree = flow.tree(t)
    tree.ensure()
    tree.verify()
    (tree.path / "unauthorized").write_text("new file")
    (tree.path / "model.py").write_text("changed\n")
    from rebuttalflow.inner_loop.isolation import git

    git(tree.path, "add", "model.py")
    git(
        tree.path,
        "-c",
        "user.name=Toy",
        "-c",
        "user.email=t@local",
        "commit",
        "-qm",
        "sensitive",
    )
    result = inspect(tree, t, flow.cfg.sensitive_paths)
    assert result.violations == ["model.py", "unauthorized"]
    assert "new file" in result.patch and "+changed" in result.patch
    with pytest.raises(StateError):
        tree.cleanup()
    (tree.path / "unauthorized").unlink()
    tree.cleanup()
    assert not tree.path.exists()


@pytest.mark.parametrize("change", ["memory", "task_hours", "project_hours", "leased"])
def test_resource_refusal_keeps_fifo_and_can_stop(lab, change):
    flow, u = lab.flow, lab.user
    t = lab.approve(
        **(
            {"max_gpu_memory_gb": 8}
            if change == "memory"
            else {"max_gpu_hours": 0}
            if change == "task_hours"
            else {}
        )
    )
    flow.cfg.resources.allowed_gpu_ids = [0]
    if change == "project_hours":
        flow.cfg.resources.max_gpu_hours = 0
    if change == "leased":
        (lab.path / "state/gpu_0.lock").write_text(
            json.dumps(
                {
                    "run_id": "live",
                    "pid": os.getpid(),
                    "acquired_at": "2025-01-01T00:00:00Z",
                }
            )
        )
    t2 = lab.approve("T2", gpu_count=0)
    for item in (t, t2):
        flow.dispatch(item, u)
    with pytest.raises(StateError, match="GPU"):
        flow.run(flow.tasks.get("T1"), u)
    with pytest.raises(StateError, match="head"):
        flow.run(flow.tasks.get("T2"), u)
    assert flow.tasks.stop(flow.tasks.get("T1"), u).status == "aborted"
    run = flow.run(flow.tasks.get("T2"), u)
    digest = morning_digest(lab.project)
    assert (
        digest["tasks"] == {"T1": "aborted", "T2": "completed"}
        and run.status == "succeeded"
    )
    assert run.run_id in (lab.path / "reports/morning_digest.md").read_text()


@pytest.mark.parametrize("adapter_cls", [ClaudeCodeAdapter, CodexAdapter])
def test_cli_adapters_pass_large_context_via_stdin(lab, tmp_path, adapter_cls):
    shim = tmp_path / f"fake-{adapter_cls.name}"
    shim.write_text(
        f"#!{sys.executable}\n"
        "import json, sys\n"
        "data = sys.stdin.read()\n"
        "print(json.dumps({'argv': sys.argv[1:], 'stdin_len': len(data)}))\n"
    )
    shim.chmod(0o700)
    work = tmp_path / f"work-{adapter_cls.name}"
    work.mkdir()
    archive = tmp_path / f"archive-{adapter_cls.name}"
    archive.mkdir()
    # Exceeds Linux MAX_ARG_STRLEN (128 KiB) when passed as a single argv entry.
    payload = "x" * 200_000
    (archive / "context.json").write_text(payload)
    cfg = lab.cfg.agents.model_copy(
        update={
            "worker_mode": "workspace",
            "binaries": {**lab.cfg.agents.binaries, adapter_cls.name: str(shim)},
            "allowed_binaries": [*lab.cfg.agents.allowed_binaries, str(shim)],
        }
    )
    code, status = adapter_cls().execute(cfg, work, archive)
    assert code == 0 and status == "succeeded"
    out = json.loads((archive / "stdout.log").read_text())
    assert out["stdin_len"] == len(payload)
    assert payload not in out["argv"]


def test_stop_poller_skips_redundant_replays_and_tolerates_lock_timeout(
    lab, monkeypatch
):
    flow, u = lab.flow, lab.user
    lab.agent("Path('experiment.py').write_text('import time; time.sleep(0.45)\\n')")
    t = lab.approve("T1", gpu_count=0)
    flow.dispatch(t, u)

    calls = 0
    original = flow.stop_requested

    def spy(key: str) -> bool:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise StateError("lock_timeout", ".lock", "busy", "retry", 3)
        return original(key)

    monkeypatch.setattr(flow, "stop_requested", spy)
    run = flow.run(flow.tasks.get("T1"), u)
    assert run.status == "succeeded"
    # First poll hits lock_timeout; second caches the log stat for subsequent ticks.
    assert calls == 2
