import hashlib
import json
import subprocess
import sys
from pathlib import Path

DEMO = Path(__file__).resolve().parents[2] / "examples/rebuttal_demo"


def test_demo_replays_from_empty_project(tmp_path):
    project = tmp_path / "offline project"
    subprocess.run(
        [sys.executable, DEMO / "run.py", "--output", project],
        cwd=tmp_path,
        timeout=180,
        check=True,
    )
    out = project / "deliverables"
    report = json.loads((out / "verification.json").read_bytes())
    assert (
        report["issues"],
        len(report["runs"]),
        report["claims"],
        report["observations"],
    ) == (23, 10, 10, 183)
    assert (
        report["reviews"],
        report["approvals"],
        report["pdf_builds"],
        report["consumed"],
        report["published"],
    ) == (6, 3, 0, 0, 0)
    [transfer] = [r for r in report["runs"] if r["plan"] == "transfer"]
    assert set(transfer["issues"]) == {"R2-Q02", "R2-Q11"}
    assert not (project / ".rebuttal/paper").exists()
    history = json.loads((out / "critiques.json").read_bytes())
    assert history == json.loads((DEMO / "reference/critiques.json").read_bytes())
    for r in ("R1", "R2", "R3"):
        original = (out / f"{r}-v1.md").read_bytes()
        final = (out / f"{r}-final.md").read_bytes()
        assert original != final == (DEMO / "reference" / f"{r}-final.md").read_bytes()
        reviewed = [c for c in history if c["block_id"] == r]
        assert [(c["version"], c["verdict"], c["content_hash"]) for c in reviewed] == [
            (1, "revise", "sha256:" + hashlib.sha256(original).hexdigest()),
            (2, "accept", "sha256:" + hashlib.sha256(final).hexdigest()),
        ]
        payload = json.loads((out / f"{r}-dry-run.json").read_bytes())
        assert payload["dry_run"] is True and payload["pdf_hash"] is None
        assert (
            payload["payload"]["note"]["content"]["rebuttal"]["value"].encode() == final
        )
        assert payload["payload"]["note"]["replyto"] == f"DEMO-{r}"

    # Present a plausible but wrong result to the scripted Critic at v2: it
    # must request another revision, not accept based on the version alone.
    packets = (
        json.loads(p.read_bytes())
        for p in (project / ".rebuttal/dispatches").glob("*/context.json")
    )
    packet = next(
        p
        for p in packets
        if p["role"] == "critic"
        and (p["context"]["binding"]["block_id"], p["context"]["binding"]["version"])
        == ("R1", 2)
    )
    ctx = packet["context"]
    wrong = ctx["draft"]["text"].replace("73.7% and 78.0%", "78.0% and 73.7%")
    assert wrong != ctx["draft"]["text"]
    ctx["draft"]["text"] = wrong
    ctx["binding"]["content_hash"] = (
        "sha256:" + hashlib.sha256(wrong.encode()).hexdigest()
    )
    bundle = tmp_path / "changed-comparison.json"
    bundle.write_text(json.dumps(packet))
    subprocess.run(
        [sys.executable, DEMO / "roles.py", bundle],
        cwd=tmp_path,
        timeout=30,
        check=True,
    )
    critique = json.loads((tmp_path / "proposal.json").read_bytes())
    assert critique["verdict"] == "revise" and "unordered" in critique["feedback"]


def test_demo_refuses_to_overwrite(tmp_path):
    marker = tmp_path / "keep.txt"
    marker.write_text("user data")
    proc = subprocess.run(
        [sys.executable, DEMO / "run.py", "--output", tmp_path],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2 and "Refusing to overwrite" in proc.stderr
    assert list(tmp_path.iterdir()) == [marker] and marker.read_text() == "user data"
