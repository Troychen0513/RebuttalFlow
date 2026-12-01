import json

import pytest
import yaml
from test_workspace_native import call, cli

from rebuttalflow.controller.domain import Domain
from rebuttalflow.controller.task_ctrl import Intent, Tasks
from rebuttalflow.orchestrator.task_flow import TaskFlow
from rebuttalflow.orchestrator.workflow import WorkflowRunner


@pytest.mark.parametrize("effect", ["supports", "weakens", "refutes", "inconclusive"])
def test_gate_two_before_drafting(project, tmp_path, effect, monkeypatch):
    planned(project, tmp_path, ["analysis", "analysis"])
    path = tmp_path / "claim.json"
    path.write_text(
        json.dumps(
            {
                "claim_id": "C001",
                "statement": "Generalizes",
                "paper_location": "Introduction",
                "claim_type": "empirical",
                "confidence_status": "hypothesis",
            }
        )
    )
    cli(
        tmp_path,
        "claim",
        "register",
        "--file",
        str(path),
        "--expected-version",
        "0",
        "--actor",
        "agent:test",
        "--reason",
        "Plan",
    )
    (tmp_path / "source.md").write_text(
        "Synthetic result; effect classified independently."
    )
    call(
        project,
        "record_external_result",
        path="source.md",
        issue_ids=["Q1"],
        claim_impacts={"C001": effect},
    )
    if effect == "supports":

        def draft(*_a, **_k):
            raise RuntimeError("drafting without Gate 2")

        monkeypatch.setattr("rebuttalflow.orchestrator.workflow.proposal", draft)
        with pytest.raises(RuntimeError, match="without Gate 2"):
            WorkflowRunner(project, Intent("controller", "test")).execute()
    else:
        cli(tmp_path, "workflow", "run", code=5)
        cli(tmp_path, "workflow", "resume", code=5)
        assert cli(tmp_path, "workflow", "status")["stage"] == "evidence"
        assert cli(tmp_path, "status")["pending_decisions"] == {"E001": ["analysis"]}
        assert any(
            f["rule"] == "gate_two_required"
            for f in call(project, "run_audit")["findings"]
        )
        with project.session() as s:
            assert not s.dispatches.items and not s.runs.items


def test_crash_after_real_run_never_relaunches(golden, tmp_path, monkeypatch):
    planned(golden, tmp_path, ["experiment", "experiment"])
    cli(tmp_path, "workflow", "run", "--response-only", code=5)
    path = next((golden.workspace.root / "tasks").glob("*/task_spec.yaml"))
    spec = yaml.safe_load(path.read_text())
    spec.update(
        hypothesis="Synthetic gain",
        acceptance_criteria=["Report all outcomes"],
        protocol={
            "dataset": {"name": "toy", "checksum": "toy-v1"},
            "baselines": ["reference"],
            "variables": ["toy_scaling"],
            "seeds": [7, 11, 17],
            "metrics": ["gain"],
            "fixed_variables": ["batch=1"],
        },
    )
    path.write_text(yaml.safe_dump(spec))
    cli(
        tmp_path,
        "task",
        "approve",
        spec["task_id"],
        "--expected-version",
        "1",
        "--actor",
        "human:test",
        "--reason",
        "CPU fixture",
    )
    run = TaskFlow.run

    def interrupted(*args, **kwargs):
        run(*args, **kwargs)
        raise RuntimeError("lost session after run")

    with monkeypatch.context() as m:
        m.setattr(TaskFlow, "run", interrupted)
        with pytest.raises(RuntimeError, match="lost session"):
            WorkflowRunner(golden, Intent("controller", "resume")).execute(resume=True)

    def stop_at_draft(*args, **kwargs):
        raise RuntimeError("reached drafting")

    monkeypatch.setattr("rebuttalflow.orchestrator.workflow.proposal", stop_at_draft)
    for _ in range(2):
        with pytest.raises(RuntimeError, match="reached drafting"):
            WorkflowRunner(golden, Intent("controller", "new session")).execute(
                resume=True
            )
    with golden.session() as s:
        assert (
            len(s.runs.items)
            == len(s.dispatches.items)
            == len(s.research.evidence)
            == 1
        )
        result = next(iter(s.research.evidence.values()))
        assert set(result.issue_ids) == {"Q1", "Q2"}
        assert all(
            result.evidence_id in s.get_issue(i).evidence_ids for i in result.issue_ids
        )


def planned(project, root, types):
    source = root / "reviews.md"
    source.write_text(
        "\n".join(f"# R{i + 1}\nConcern about {t}." for i, t in enumerate(types))
    )
    snap = cli(root, "review", "import-text", str(source))
    issues = [
        {
            "id": f"Q{i + 1}",
            "review_id": f"R{i + 1}",
            "source_note_id": f"local-R{i + 1}",
            "original_quote": f"Concern about {t}.",
            "summary": t,
            "concern": t,
            "type": "other",
            "route": "clarification",
            "response_strategy": "Address scope",
        }
        for i, t in enumerate(types)
    ]
    strategies = []
    for t in dict.fromkeys(types):
        keys = [row["id"] for row, kind in zip(issues, types, strict=True) if kind == t]
        strategies.append(
            {
                "strategy_id": t,
                "issue_ids": keys,
                "strategy_type": t,
                "rationale": "Review scope",
                "expected_outcome": "Document result",
                "cluster_id": "shared" if len(keys) > 1 else None,
                "required_actions": [
                    {
                        "action_type": "run",
                        "description": "Offline CPU",
                        "requires_task": True,
                    }
                ]
                if t == "experiment"
                else [],
            }
        )
    clusters = [
        {
            "cluster_id": "shared",
            "issue_ids": s["issue_ids"],
            "title": "Shared scope",
            "summary": "Overlap",
        }
        for s in strategies
        if s["cluster_id"]
    ]
    call(
        project,
        "propose_plan",
        snapshot_id=snap["snapshot_id"],
        issues=issues,
        clusters=clusters,
        strategies=strategies,
    )
    cli(
        root,
        "plan",
        "confirm",
        "--all-proposed",
        "--actor",
        "human:test",
        "--reason",
        "Reviewed quotes",
    )


def test_six_routes_and_shared_crash_recovery(project, tmp_path, monkeypatch):
    planned(
        project,
        tmp_path,
        [
            "clarification",
            "writing",
            "analysis",
            "experiment",
            "limitation",
            "mixed",
            "experiment",
        ],
    )
    plan = cli(tmp_path, "next")
    assert plan["strategy_routes"] == {
        "clarification": "draft",
        "writing": "manuscript",
        "analysis": "external_result",
        "experiment": "local_task",
        "limitation": "disposition",
        "mixed": "draft",
    }
    cli(tmp_path, "workflow", "run", "--response-only", code=5)
    call(
        project,
        "record_manuscript_change",
        change_id="M",
        summary="Correct notation",
        issue_ids=["Q2"],
        strategy_ids=["writing"],
    )
    src = tmp_path / "result.md"
    src.write_text("Synthetic analysis")
    call(project, "record_external_result", path="result.md", issue_ids=["Q3"])
    ver = call(project, "get_context", entity_type="issue", entity_id="Q5")["entity"][
        "version"
    ]
    Domain(project).disposition(
        "Q5", "limitation_acknowledged", "Not feasible this week", ver, "human:test"
    )
    original = Tasks.create

    def crash_after_commit(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("injected after durable task creation")

    with monkeypatch.context() as m:
        m.setattr(Tasks, "create", crash_after_commit)
        with pytest.raises(RuntimeError, match="injected"):
            WorkflowRunner(project, Intent("controller", "resume")).execute(resume=True)
    for _ in range(2):
        cli(tmp_path, "workflow", "resume", code=5)
    with project.session() as s:
        assert len(s.tasks.items) == 1
        assert set(next(iter(s.tasks.items.values())).linked_issue_ids) == {"Q4", "Q7"}
        assert not s.runs.items and not s.dispatches.items
    digest = cli(tmp_path, "digest")
    assert len(digest["reviewers"]) == 7 and digest["next_actions"]
    ctx = cli(tmp_path, "draft", "generate")
    assert (
        ctx["strategies"]["writing"]["strategy_type"] == "writing"
        and "M" in ctx["manuscript_changes"]
    )


def test_mcp_shared_task_cannot_overwrite_or_lock(lab, tmp_path):
    p = lab.project
    planned(p, tmp_path, ["experiment", "experiment"])
    spec = lab.spec("Shared").model_dump(mode="json")
    spec["linked_issue_ids"] = ["Q1", "Q2"]
    data = {"strategy_id": "experiment", "spec": spec}
    assert call(p, "create_or_update_task", **data)["version"] == 1
    spec["objective"] = "Measure both reviewers' control"
    assert call(p, "create_or_update_task", **data, expected_version=1)["version"] == 2
    before = p.workspace.log.read_bytes()
    for change in [
        {"expected_version": 1},
        {"expected_version": 2, "strategy_id": "unknown"},
        {"expected_version": 2, "spec": {**spec, "status": "protocol_locked"}},
    ]:
        with pytest.raises(AssertionError):
            call(p, "create_or_update_task", **{**data, **change})
    assert before == p.workspace.log.read_bytes()
    assert (
        call(p, "get_context", entity_type="task", entity_id="Shared")["entity"][
            "status"
        ]
        == "draft"
    )
    assert "git" in call(p, "get_manuscript_status")
