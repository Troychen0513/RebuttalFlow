"""Export public showcase data from a completed examples/rebuttal_demo/run.py replay."""

import hashlib
import json
import sys
from pathlib import Path
from statistics import mean

import yaml

SITE = Path(__file__).resolve().parents[1]
FIXTURE = SITE.parent / "examples/rebuttal_demo"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def export(root):
    out = root / "deliverables"
    state = root / ".rebuttal"
    report = read(out / "verification.json")
    critiques = read(out / "critiques.json")
    assert report["simulation"] and report["published"] == report["consumed"] == 0
    assert critiques == read(FIXTURE / "reference/critiques.json")
    audit = read(state / "audits/audit_report.json")
    assert audit["passed"]
    reviews = yaml.safe_load((FIXTURE / "reviews.yaml").read_text())
    issues = []
    for key in ("R1-Q01", "R2-Q02", "R3-Q02"):
        block, q = key.split("-Q")
        quote = reviews[block][int(q) - 1]["quote"]
        (run,) = [r for r in report["runs"] if key in r["issues"]]
        spec = yaml.safe_load(
            (state / "tasks" / run["task"] / "task_spec.yaml").read_text()
        )
        metrics = (state / "runs" / run["run"] / "metrics.json").read_bytes()
        assert run["protocol_hash"] == spec["protocol_hash"]
        assert run["metrics_sha256"] == "sha256:" + hashlib.sha256(metrics).hexdigest()
        rows = json.loads(metrics)["observations"]
        metric = spec["protocol"]["metrics"][0]
        conditions = spec["protocol"]["variables"]
        arms = spec["protocol"]["baselines"]
        values = [
            [
                round(
                    mean(
                        row["metrics"][metric]
                        for row in rows
                        if row["baseline"] == arm and row["variable"] == c
                    ),
                    1,
                )
                for arm in arms
            ]
            for c in conditions
        ]
        dry = read(out / f"{block}-dry-run.json")
        final = (FIXTURE / f"reference/{block}-final.md").read_text()
        assert dry["payload"]["note"]["forum"] == "OFFLINE-DEMO-NOT-A-SUBMISSION"
        assert final == dry["payload"]["note"]["content"]["rebuttal"]["value"]
        versions = [(out / f"{block}-v1.md").read_text(), final]
        anchor = f"**{key}. {quote}**\n\n"
        excerpts = [v.split(anchor)[1].split("\n\n")[0] for v in versions]
        decisions = [r for r in critiques if r["block_id"] == block]
        for v, d in zip(versions, decisions, strict=True):
            assert (
                d["content_hash"] == "sha256:" + hashlib.sha256(v.encode()).hexdigest()
            )
        issues.append(
            {
                "key": key,
                "block": block,
                "quote": quote,
                "run": run,
                "hypothesis": spec["hypothesis"],
                "arms": arms,
                "conditions": conditions,
                "metric": metric,
                "values": values,
                "seeds": spec["protocol"]["seeds"],
                "paths": spec["code"]["allowed_edit_paths"],
                "gpu": spec["budget"]["gpu_count"],
                "excerpts": excerpts,
                "critiques": decisions,
                "dry": dry,
            }
        )
    return {
        "issues": issues,
        "audit": audit["findings"],
        "issueCount": report["issues"],
        "runCount": len(report["runs"]),
        "observations": report["observations"],
        "published": report["published"],
    }


if __name__ == "__main__":
    data = export(Path(sys.argv[1]))
    (SITE / "src/data/fixture.json").write_text(json.dumps(data, indent=2) + "\n")
