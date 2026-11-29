import json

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
