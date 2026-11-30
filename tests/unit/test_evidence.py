import json
from dataclasses import replace
from datetime import timedelta

import pytest

from rebuttalflow.controller.evidence_ctrl import EvidenceController, Sample, samples
from rebuttalflow.controller.project import StateError
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.inner_loop.evidence import assess
from rebuttalflow.models.claim import Claim
from rebuttalflow.models.run import RunStatus


def test_checks_independent_and_negative_attempts_visible(lab, attempt):
    r = attempt("T1")
    t = lab.flow.tasks.get("T1")
    with lab.project.session() as s:
        [sample] = samples(lab.project.workspace, s, t)
    good = assess("E001", t, [sample])
    assert good.metrics["summary"] == [
        {
            "baseline": "base",
            "variable": "model",
            "metric": "gain",
            "n": 3,
            "mean": 0,
            "median": 0,
            "std": 1,
        }
    ]
    assert r"\toprule" in good.latex_table and "| base | model |" in good.markdown_table
    assert good.validation_report["negative_results"]
    variants = [
        ({"protocol_hash": "sha256:" + "0" * 64}, "protocol"),
        ({"dataset_checksum": None, "config_checksum": None, "seed": None}, "metadata"),
        ({"gpu_allocation": [{"model": "other"}]}, "fairness"),
        ({"status": RunStatus.FAILED, "failure_reason": "oom"}, "execution"),
    ]
    for change, check in variants:
        other = Sample(
            r.model_copy(update={"run_id": "run_20261129_120000_ac", **change}),
            sample.metrics,
            None,
        )
        result = assess("E002", t, [sample, other])
        assert (
            result.source_run_ids == [r.run_id, other.run.run_id]
            and result.validation_status == "rejected"
        )
        report = result.validation_report
        assert (
            not report[check] and report["diagnostics"] and report["negative_results"]
        )
        if check == "execution":
            assert report["failed_runs"] == [other.run.run_id]
    for patch, category in [
        ({"precision": "fp16"}, "fairness"),
        ({"protocol_deviation": "different split"}, "fairness"),
        ({"fixed_variables": []}, "fairness"),
        ({"metrics": {"gain": float("inf")}}, "coverage"),
        ({"baseline": "extra"}, "coverage"),
        ({"metrics": {}}, "coverage"),
    ]:
        raw = json.loads(sample.metrics)
        raw["observations"][2].update(patch)
        e = assess("E001", t, [Sample(r, json.dumps(raw).encode(), None)])
        assert e.validation_status == "rejected" and not e.validation_report[category]
        assert e.validation_report["negative_results"]


def test_evidence_claims_versions_artifacts_and_replay(lab, attempt):
    ctrl = EvidenceController(lab.project)
    u = lab.user
    dry = Intent(u.actor, u.reason, True)
    with pytest.raises(StateError):
        ctrl.validate("no-task", assess, u)
    lab.approve("empty")
    with pytest.raises(StateError, match="archived run"):
        ctrl.validate("empty", assess, u)
    for key in ("T1", "T2"):
        attempt(key)
        t = lab.flow.tasks.get(key)
        with pytest.raises(StateError, match="version"):
            ctrl.validate(key, assess, u, t.version + 1)
        assert ctrl.validate(key, assess, dry).validation_status == "validated"
        e = ctrl.validate(key, assess, u, t.version)
        with pytest.raises(StateError, match="human"):
            ctrl.verify(e.evidence_id, 1, Intent("agent:writer", "untrusted"))
        v = ctrl.verify(e.evidence_id, 1, u)
        assert ctrl.validate(key, assess, u) == v
    c = Claim(
        claim_id="C001",
        statement="A scoped statement",
        paper_location="Table 1",
        claim_type="empirical",
        confidence_status="proposed",
        supporting_evidence_ids=["E001"],
        contradicting_evidence_ids=["E002"],
        unverified_assumptions=["same population"],
    )
    with pytest.raises(StateError):
        ctrl.confirm("C001", 0, u)
    with pytest.raises(StateError):
        ctrl.mapping(
            c.model_copy(update={"contradicting_evidence_ids": ["E001"]}), 0, u
        )
    with pytest.raises(StateError):
        ctrl.mapping(c.model_copy(update={"supporting_evidence_ids": ["E404"]}), 0, u)
    m = ctrl.mapping(c, 0, u)
    assert not m.confirmed_by
    with pytest.raises(StateError, match="version"):
        ctrl.confirm("C001", 0, u)
    assert ctrl.confirm("C001", 1, u).confirmed_by == u.actor
    assert (
        "Contradicts / limits: E002" in (lab.path / "claims/claim_map.md").read_text()
    )
    assert not ctrl.mapping(c, 2, u).confirmed_by
    # A hand edit to results cannot grant a claim or change the committed evidence.
    metrics = next((lab.path / "runs").glob("*/metrics.json"))
    original = metrics.read_bytes()
    metrics.write_text("{}")
    with pytest.raises(StateError, match="stale"):
        ctrl.confirm("C001", 3, u)
    metrics.write_bytes(original)
    path = lab.path / "evidence/E001/evidence.json"
    raw = path.read_bytes()
    path.unlink()
    lab.project.rebuild()
    assert path.read_bytes() == raw


def test_dirty_run_requires_the_archived_code_that_produced_its_metrics(lab, attempt):
    run = attempt("T1")
    assert run.worktree_dirty
    ctrl = EvidenceController(lab.project)
    ev = ctrl.validate("T1", assess, lab.user)
    assert ev.validation_status == "validated"
    patch = lab.path / "runs" / run.run_id / "code.patch"
    patch.write_bytes(patch.read_bytes() + b"\n")
    with pytest.raises(StateError, match="stale"):
        ctrl.verify(ev.evidence_id, ev.version, lab.user)
    rejected = ctrl.validate("T1", assess, lab.user)
    assert (
        rejected.validation_status == "rejected"
        and not rejected.validation_report["archives"]
    )


@pytest.mark.parametrize("dirty", [True, False])
def test_legacy_run_does_not_gain_provenance_from_a_present_day_patch(
    lab, attempt, dirty
):
    run = attempt("T1")
    legacy = run.model_copy(update={"code_patch_sha256": None, "worktree_dirty": dirty})
    manifest = lab.path / "runs" / run.run_id / "manifest.json"
    manifest.write_text(legacy.model_dump_json(exclude={"code_patch_sha256"}))
    with lab.project.session() as s:
        s.runs.items[run.run_id] = legacy
        [sample] = samples(lab.project.workspace, s, s.tasks.items["T1"])
    assert bool(sample.error) == dirty


def test_repaired_engineering_error_validates_while_staying_visible(lab):
    flow, u = lab.flow, lab.user
    spec = lab.spec("T1", gpu_count=0, max_retries=1)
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
    raw = json.dumps({"observations": rows})
    fixed = (
        f"import os; from pathlib import Path; "
        f"Path(os.environ['REBUTTAL_METRICS_PATH']).write_text({raw!r})"
    )
    lab.agent(
        f"Path('experiment.py').write_text({fixed!r} if ctx['role'] == 'repair' else 'def broken(:')"
    )
    t = flow.tasks.create("R2-W1", spec, u)
    t = flow.approve(t, u)
    flow.dispatch(t, u)
    repaired_run = flow.run(flow.tasks.get("T1"), u, with_repair=True)
    assert repaired_run.status == "succeeded" and repaired_run.auto_repair_record
    failed_id = repaired_run.auto_repair_record["previous_run"]

    ctrl = EvidenceController(lab.project)
    ev = ctrl.validate("T1", assess, u)
    assert ev.validation_status == "validated"
    assert ev.source_run_ids == [failed_id, repaired_run.run_id]
    assert ev.validation_report["execution"] is True
    assert ev.validation_report["coverage"] is True
    assert ev.validation_report["failed_runs"] == [failed_id]
    assert ev.validation_report["negative_results"]

    # Unrepaired failures and invalid repair records must still be rejected.
    with lab.project.session() as s:
        pair = samples(lab.project.workspace, s, s.tasks.items["T1"])
    failed_sample, ok_sample = pair
    orphan = assess("E007", t, [ok_sample])
    assert (
        orphan.validation_status == "rejected"
        and not orphan.validation_report["execution"]
    )
    unlinked = Sample(
        ok_sample.run.model_copy(update={"auto_repair_record": None}),
        ok_sample.metrics,
        None,
    )
    assert assess("E002", t, [failed_sample, unlinked]).validation_status == "rejected"
    touched = replace(
        ok_sample,
        run=ok_sample.run.model_copy(
            update={
                "auto_repair_record": {
                    **ok_sample.run.auto_repair_record,
                    "sensitive_paths_touched": True,
                }
            }
        ),
    )
    assert assess("E003", t, [failed_sample, touched]).validation_status == "rejected"
    oom = Sample(
        failed_sample.run.model_copy(update={"failure_reason": "oom"}),
        failed_sample.metrics,
        None,
    )
    assert assess("E004", t, [oom, ok_sample]).validation_status == "rejected"

    overlapping = replace(
        failed_sample,
        run=failed_sample.run.model_copy(
            update={"finished_at": ok_sample.run.started_at + timedelta(seconds=1)}
        ),
    )
    assert assess("E005", t, [overlapping, ok_sample]).validation_status == "rejected"

    wrong_dispatch = replace(
        ok_sample,
        repair_dispatch=ok_sample.repair_dispatch.model_copy(update={"role": "coding"}),
    )
    assert (
        assess("E006", t, [failed_sample, wrong_dispatch]).validation_status
        == "rejected"
    )

    dispatch = lab.path / "dispatches" / repaired_run.auto_repair_record["dispatch_id"]
    (dispatch / "manifest.json").unlink()
    with pytest.raises(StateError, match="stale"):
        ctrl.verify(ev.evidence_id, ev.version, u)
    rejected = ctrl.validate("T1", assess, u)
    assert rejected.validation_status == "rejected"
    assert not rejected.validation_report["archives"]
