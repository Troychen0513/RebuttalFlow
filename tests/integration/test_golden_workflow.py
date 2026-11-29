import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

FIX = Path(__file__).parents[1] / "fixtures/golden_rebuttal"


@pytest.mark.parametrize("response_only", [False, True])
def test_golden_five_issues(golden, tmp_path, response_only):
    root = golden.workspace.root
    if response_only:
        cfg = golden.validate_config().model_dump(mode="json")
        cfg["venue"].update(character_limit=600, verified_by_human=True)
        cfg["openreview"].update(
            forum_id="paper01",
            targets={
                "general": {
                    "note_type": "Rebuttal",
                    "invitation": "Example/2026/-/Rebuttal",
                    "content_field": "rebuttal",
                    "signatures": ["Example/Authors"],
                    "readers": ["Example"],
                    "writers": ["Example/Authors"],
                }
            },
        )
        (root / "config.yaml").write_text(yaml.safe_dump(cfg))

    def cli(*args, exit_code=0):
        cmd = [
            str(Path(sys.executable).with_name("rebuttal")),
            "--project-dir",
            str(tmp_path),
            "--json",
            *map(str, args),
        ]
        proc = subprocess.run(
            cmd, check=False, capture_output=True, text=True, timeout=30
        )
        assert proc.returncode == exit_code, (proc.stdout, proc.stderr, cmd)
        return json.loads(proc.stdout or proc.stderr)

    flags = ["--actor", "human:editor", "--reason", "Reviewed original artifacts"]

    def resume(code=0):
        return cli("workflow", "resume", exit_code=code)

    assert cli("--dry-run", "workflow", "run", "--local", FIX / "reviews.json")[
        "dry_run"
    ]
    opts = ["--response-only"] if response_only else []
    cli("workflow", "run", "--local", FIX / "reviews.json", *opts, exit_code=5)
    if not response_only:
        cli("workflow", "run", "--response-only", exit_code=3)
    assert cli("workflow", "status")["stage"] == "confirm"
    issues = cli("issue", "list")
    assert len(issues) == 5
    for i in issues:
        cli("issue", "confirm", i["id"], "--expected-version", i["version"], *flags)
    resume(5)
    assert cli("workflow", "status")["stage"] == "planning"
    [specfile] = list((root / "tasks").glob("*/task_spec.yaml"))
    t = yaml.safe_load(specfile.read_text())
    assert set(t["linked_issue_ids"]) == {"R1-W1", "R2-W1"}
    t.update(
        hypothesis="Scaling gain may be negative",
        acceptance_criteria=["Report every measurement"],
        protocol={
            "dataset": {"name": "toy", "checksum": "toy-v1"},
            "baselines": ["reference"],
            "variables": ["toy_scaling"],
            "seeds": [7, 11, 17],
            "metrics": ["gain"],
            "fixed_variables": ["batch=1"],
        },
    )
    specfile.write_text(yaml.safe_dump(t))
    cli("task", "approve", t["task_id"], "--expected-version", 1, *flags)
    resume(5)
    assert cli("workflow", "status")["stage"] == "evidence"
    e = cli("evidence", "show", "E001")
    assert (
        e["metrics"]["summary"][0]["n"] == 3
        and e["validation_report"]["negative_results"]
    )
    assert e["validation_status"] == "validated" and not e["human_verified"]
    for suffix in ("md", "tex"):
        assert (root / f"results/tables/E001.{suffix}").read_bytes() == (
            root / f"evidence/E001/tables/E001.{suffix}"
        ).read_bytes()
    cli("evidence", "verify", "E001", "--expected-version", 1, *flags)
    resume(5)
    assert cli("workflow", "status")["stage"] == "claims"
    claim = tmp_path / "claim.json"
    claim.write_text(
        json.dumps(
            {
                "claim_id": "C001",
                "statement": "Gains are not consistently positive.",
                "paper_location": "Table 1",
                "claim_type": "empirical",
                "supporting_evidence_ids": ["E001"],
                "confidence_status": "scoped to the toy dataset",
            }
        )
    )
    cli("claim", "register", "--file", claim, "--expected-version", 0, *flags)
    cli("claim", "confirm", "C001", "--expected-version", 1, *flags)
    resume(4)
    report = json.loads((root / "audits/audit_report.json").read_text())
    assert {f["rule"] for f in report["findings"] if f["level"] == "FAIL"} == {
        "version_sync_linter",
        "latex_ref_linter",
    }
    cli("preview", exit_code=4)
    bundle = cli("draft", "generate")
    [author] = [
        p
        for p in (root / "dispatches").glob("*/manifest.json")
        if json.loads(p.read_text())["role"] == "author"
    ]
    data = json.loads(
        Path(json.loads(author.read_text())["expected_output_path"]).read_text()
    )
    data.update(
        text=data["text"].replace("Table 99", "Table 1"),
        pdf_hash=None if response_only else bundle["paper"]["pdf_sha256"],
        issue_versions={i["id"]: i["version"] for i in bundle["issues"]},
    )
    if response_only:
        assert bundle["response_only"] and bundle["paper"] is None
        assert cli("workflow", "status")["response_only"]
        assert not (root / "paper").exists()
        data.update(
            text="Across three toy seeds, gains were not always positive [E001, C001].",
            paper_edit_locations=[],
        )
    corrected = tmp_path / "corrected.json"
    corrected.write_text(json.dumps(data))
    cli("draft", "generate", "--file", corrected, "--expected-version", 1, *flags)
    preview = resume()
    assert (
        preview["mode"] == "local_human_review"
        and preview["responses"][0]["text"] == data["text"]
    )
    assert cli("status")["issues"] == {"audited": 5}
    assert len(list((root / "runs").iterdir())) == 1
    snapshots = {p: p.read_bytes() for p in (root / "state").glob("*.json")}
    derived = {
        p: p.read_bytes()
        for folder in ["evidence", "claims", "results"]
        for p in (root / folder).rglob("*")
        if p.is_file()
    }
    log = (root / "state/events.jsonl").read_bytes()
    for p in [*snapshots, *derived]:
        p.unlink()
    cli("state", "rebuild")
    assert all(p.read_bytes() == raw for p, raw in {**snapshots, **derived}.items())
    assert resume() == preview and (root / "state/events.jsonl").read_bytes() == log
    if response_only:
        review = cli("draft", "review", "general", "--start-version", "2")
        assert (
            review["passed"] and review["verdict"] == "accept" and review["rounds"] == 2
        )
        final = cli("preview")["responses"][0]["text"]
        ticket = cli("approval", "create", "--block", "general", *flags)
        before = (root / "state/events.jsonl").read_bytes()
        edit = cli("submit", "--approval", ticket["approval_id"], "--dry-run")
        assert edit["dry_run"] and edit["pdf_hash"] is None
        assert edit["payload"]["note"]["content"]["rebuttal"]["value"] == final
        assert (root / "state/events.jsonl").read_bytes() == before
