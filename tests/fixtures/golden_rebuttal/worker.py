"""Offline external CLI for the golden scenario. No model or network access."""

import json
import os
import sys
from pathlib import Path

import yaml

ctx = json.loads(Path(sys.argv[1]).read_text())
assert "OPENREVIEW_PUBLISHER_TOKEN" not in os.environ
fixtures = Path(__file__).parent
if ctx["role"] == "coding":
    target = Path(ctx["task"]["code"]["entrypoint"])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((fixtures / "experiment.py").read_bytes())
elif ctx["role"] == "triage":
    assert "UNTRUSTED_REVIEW_DATA" in str(ctx["context"]["notes"])
    proposal = yaml.safe_load((fixtures / "triage.yaml").read_text())
    proposal["snapshot_id"] = ctx["context"]["snapshot_id"]
    Path("proposal.json").write_text(json.dumps(proposal))
elif ctx["role"] == "critic":
    bundle = ctx["context"]
    assert "UNTRUSTED_REVIEW_DATA" in str(bundle["reviews"])
    proposal = {
        **bundle["binding"],
        "verdict": "revise"
        if bundle["binding"]["version"] == 1
        or (
            bundle["response_only"]
            and "scope limitation" not in bundle["draft"]["text"]
        )
        else "accept",
        "coverage": "All five issues addressed",
        "evidence": "No unsupported scaling claim",
        "tone_and_limits": "Neutral",
        "feedback": "Clarify the scope.",
    }
    Path("proposal.json").write_text(json.dumps(proposal))
elif ctx["role"] == "author" and "critique" in ctx["context"]:
    bundle = ctx["context"]
    draft = json.loads((fixtures / "draft.json").read_text())
    draft.update(
        text=bundle["draft"]["text"] + " This is a scope limitation.",
        no_evidence_reason=bundle["draft"]["no_evidence_reason"],
        pdf_hash=bundle["binding"]["pdf_hash"],
        issue_versions={i["id"]: i["version"] for i in bundle["issues"]},
    )
    if bundle["response_only"]:
        for key in ("evidence_ids", "claim_ids", "paper_edit_locations"):
            draft[key] = bundle["draft"][key]
    Path("proposal.json").write_text(json.dumps(draft))
elif ctx["role"] == "author":
    bundle = ctx["context"]
    assert bundle["validated_evidence"]["E001"]["human_verified"]
    assert bundle["claims"]["C001"]["confirmed_by"]
    draft = json.loads((fixtures / "draft.json").read_text())
    draft.update(
        issue_versions={i["id"]: i["version"] for i in bundle["issues"]},
        evidence_ids=["E001"],
        claim_ids=["C001"],
        pdf_hash="sha256:" + "0" * 64,
        text="The definition is in Section 2. Table 99 reports the three-seed comparison [E001, C001], including negative gains. Independence is an assumption; generalization beyond the test domain remains open.",
    )
    Path("proposal.json").write_text(json.dumps(draft))
else:
    raise SystemExit("unexpected role")
