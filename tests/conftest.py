import os
import subprocess
import sys

import pytest
import yaml

from rebuttalflow.controller.issue_ctrl import Issues
from rebuttalflow.controller.project import Project
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.models.run import Gpu
from rebuttalflow.models.task import TaskSpec
from rebuttalflow.orchestrator.task_flow import TaskFlow


@pytest.fixture
def project(tmp_path):
    result = Project(tmp_path, lock_timeout=0.25)
    result.init()
    return result


@pytest.fixture
def issue_data():
    return {
        "id": "R2-W1",
        "review_id": "reviewer_2",
        "source_note_id": "note1",
        "original_quote": "  Where are the results?  ",
        "summary": "Results",
        "concern": "Missing baseline",
        "type": "empirical",
        "cluster": "scaling",
    }


@pytest.fixture
def issues(project, issue_data):
    ctrl = Issues(project)
    ctrl.create(issue_data, actor="agent:planner", reason="Imported reviewer concern")
    return ctrl


class Probe:
    def devices(self):
        return [Gpu(id=i, model="offline", free_gb=8, driver="fake") for i in (0, 1)]


@pytest.fixture
def lab(project, issues, tmp_path, monkeypatch):
    repo = tmp_path / "code"
    repo.mkdir()

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(repo), *args], check=True, text=True, capture_output=True
        ).stdout.strip()

    git("init", "-q")
    (repo / "model.py").write_text("batch_size = 8\n")
    git("add", "model.py")
    git(
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@localhost",
        "commit",
        "-qm",
        "base",
    )
    binary = tmp_path / "fake-agent"

    def agent(body):
        binary.write_text(
            f"#!{sys.executable}\nimport sys,os,json,time,subprocess\nfrom pathlib import Path\nctx=json.loads(Path(sys.argv[1]).read_text())\n"
            + body
            + "\n"
        )
        binary.chmod(0o700)

    agent("Path('experiment.py').write_text(\"print('ok')\\n\")")
    cfg = project.validate_config()
    cfg.paths.code_root = "code"
    cfg.resources.allowed_gpu_ids = [0, 1]
    cfg.resources.max_gpu_hours = 1
    cfg.resources.gpu_memory_margin_gb = 1
    cfg.agents.default_adapter = "mock"
    cfg.agents.binaries["mock"] = str(binary)
    cfg.agents.allowed_binaries.append(str(binary))
    cfg.sensitive_paths = ["model.py"]

    def config():
        (project.workspace.root / "config.yaml").write_text(
            yaml.safe_dump(cfg.model_dump(mode="json"))
        )

    config()
    nvidia = tmp_path / "nvidia-smi"
    nvidia.write_text(
        "#!/bin/sh\nprintf '0, offline, 8192, fake\\n1, offline, 8192, fake\\n'\n"
    )
    nvidia.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])

    flow = TaskFlow(project, Probe())
    user = Intent("human:test", "approved offline toy")

    def spec(key="T1", **budget):
        return TaskSpec.model_validate(
            {
                "task_id": key,
                "title": "toy",
                "task_type": "empirical",
                "linked_issue_ids": ["R2-W1"],
                "objective": "compare toys",
                "hypothesis": "a measurable difference",
                "code": {
                    "repository": ".",
                    "base_commit": "HEAD",
                    "entrypoint": "experiment.py",
                    "allowed_edit_paths": ["experiment.py", "model.py"],
                },
                "protocol": {
                    "dataset": {"name": "toy", "version": "1"},
                    "baselines": ["base"],
                    "variables": ["model"],
                    "fixed_variables": ["batch_size=8"],
                    "metrics": ["gain"],
                    "seeds": [42],
                },
                "budget": {
                    "gpu_count": 1,
                    "max_gpu_hours": 0.1,
                    "max_wall_time_minutes": 1,
                    "max_retries": 1,
                    "max_gpu_memory_gb": 5,
                    **budget,
                },
                "acceptance_criteria": ["report result including negatives"],
            }
        )

    def approve(key="T1", **budget):
        t = flow.tasks.create("R2-W1", spec(key, **budget), user)
        return flow.approve(t, user)

    class Lab:
        pass

    result = Lab()
    (
        result.flow,
        result.user,
        result.spec,
        result.approve,
        result.agent,
        result.cfg,
        result.config,
        result.repo,
    ) = flow, user, spec, approve, agent, cfg, config, repo
    result.path = project.workspace.root
    result.project = project
    return result
