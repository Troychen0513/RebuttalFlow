import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from rebuttalflow.controller.issue_ctrl import Issues
from rebuttalflow.controller.project import Project
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.models.run import Gpu
from rebuttalflow.models.task import TaskSpec
from rebuttalflow.orchestrator.task_flow import TaskFlow

GOLDEN = Path(__file__).parent / "fixtures/golden_rebuttal"
pytest_plugins = ["publish_support"]


@pytest.fixture
def golden(project, tmp_path, monkeypatch):
    """Installed CLI workers, local Git sources and a stand-in latexmk executable."""
    paper = tmp_path / "paper"
    paper.mkdir()
    (paper / "main.tex").write_text(
        r"\documentclass{article}\newcommand{\rev}[1]{#1}\begin{document}"
        r"\section{Introduction}\section{Method}\label{sec:method}\rev{Toy}"
        r"\begin{table}\caption{Toy gain}\label{tab:toy}\end{table}\end{document}"
    )
    for args in (
        ["init", "-q"],
        ["add", "main.tex"],
        [
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=test@local",
            "commit",
            "-qm",
            "paper",
        ],
    ):
        subprocess.run(
            ["git", "-C", str(paper), *args], capture_output=True, check=True
        )
    fake = tmp_path / "fake-worker"
    fake.write_text(
        f"#!{sys.executable}\nimport runpy\nrunpy.run_path({str(GOLDEN / 'worker.py')!r},run_name='__main__')\n"
    )
    fake.chmod(0o700)
    latex = tmp_path / "latexmk"
    latex.write_text(
        f"#!{sys.executable}\nimport sys\nfrom pathlib import Path\no=Path(next(a.split('=',1)[1] for a in sys.argv if a.startswith('-outdir=')))\nn=Path(sys.argv[-1]).stem\n(o/(n+'.pdf')).write_bytes(b'%PDF-1.4 offline test fixture')\n(o/(n+'.aux')).write_text("
        + repr(
            "\\newlabel{sec:method}{{2}{1}{Method}{section.2}{}}\n\\newlabel{tab:toy}{{1}{2}{}{table.1}{}}\n"
        )
        + ")\nprint('offline compiler')\n"
    )
    latex.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    cfg = project.validate_config()
    cfg.paths.code_root = cfg.paths.paper_root = "paper"
    cfg.paths.main_tex = "main.tex"
    cfg.agents.default_adapter = "mock"
    cfg.agents.binaries["mock"] = str(fake)
    cfg.agents.allowed_binaries.append(str(fake))
    (project.workspace.root / "config.yaml").write_text(
        yaml.safe_dump(cfg.model_dump(mode="json"))
    )
    return project


@pytest.fixture
def project(tmp_path):
    result = Project(tmp_path, lock_timeout=0.25)
    result.init()
    return result


@pytest.fixture
def attempt(lab):
    """Run a CPU task via the external fake worker, not by editing snapshots."""

    def execute(key, *, kind="valid"):
        spec = lab.spec(key, gpu_count=0)
        spec.protocol.dataset.checksum = "fixture-v1"
        spec.protocol.seeds = [1, 2, 3]
        rows = [
            {
                "baseline": "base",
                "variable": "model",
                "seed": seed,
                "precision": "fp32",
                "fixed_variables": ["batch_size=8"],
                "protocol_deviation": None,
                "metrics": {"gain": seed - 2},
            }
            for seed in (1, 2, 3)
        ]
        if kind == "missing_seed":
            rows.pop()
        if kind == "nan":
            rows[-1]["metrics"]["gain"] = float("nan")
        raw = json.dumps({"observations": rows})
        code = (
            "pass"
            if kind == "no_file"
            else f"import os;from pathlib import Path;Path(os.environ['REBUTTAL_METRICS_PATH']).write_text({raw!r})"
        )
        lab.agent(f"Path('experiment.py').write_text({code!r})")
        t = lab.flow.tasks.create("R2-W1", spec, lab.user)
        t = lab.flow.approve(t, lab.user)
        lab.flow.dispatch(t, lab.user)
        return lab.flow.run(lab.flow.tasks.get(key), lab.user)

    return execute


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
