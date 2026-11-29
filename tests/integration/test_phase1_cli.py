"""Installed CLI acceptance path; also runnable directly with an empty project path."""

import json
import shlex
import subprocess
import sys
from pathlib import Path

import yaml

FIX = Path(__file__).resolve().parents[1] / "fixtures/golden_rebuttal"


def exercise(root, verbose=False):
    exe = Path(sys.executable).with_name("rebuttal")

    def cli(*args, code=0):
        cmd = [str(exe), "--project-dir", str(root), "--json", *map(str, args)]
        run = subprocess.run(
            cmd, text=True, capture_output=True, timeout=20, check=False
        )
        if verbose:
            print(
                "$",
                shlex.join(cmd),
                f"\n{run.stdout}{run.stderr}[exit {run.returncode}]",
            )
        assert run.returncode == code, (cmd, run.stdout, run.stderr)
        return json.loads(run.stdout or run.stderr)

    cli("init")
    ws = root / ".rebuttal"
    fx = FIX / "reviews.json"
    preview_fetch = cli("--dry-run", "review", "fetch", "--local", fx)
    assert preview_fetch["added"] and not list((ws / "raw_reviews").iterdir())
    first = cli("review", "fetch", "--local", fx)
    assert cli("review", "fetch", "--local", fx)["deduplicated"]
    data = json.loads(fx.read_text())
    data["reviews"][0]["content"]["questions"]["value"] += " Please clarify."
    data["discussion"] = [{"id": "comment2", "content": {"comment": "Following up."}}]
    updated = root / "updated.json"
    updated.write_text(json.dumps(data))
    second = cli("review", "fetch", "--local", updated)
    delta = cli("review", "diff")
    assert (delta["edited"], delta["deleted"], delta["added"]) == (
        ["n1"],
        ["comment1"],
        ["comment2"],
    )
    assert first["snapshot_id"] != second["snapshot_id"]
    assert "UNTRUSTED_REVIEW_DATA" in cli("review", "show", "n1")["notes"][0]["raw"]
    config_path = ws / "config.yaml"
    cfg = yaml.safe_load(config_path.read_text())
    assert (
        cfg["venue_suggestion"]["character_limit"] == 600
        and not cfg["venue_suggestion"]["verified_by_human"]
    )
    cfg["venue"].update(character_limit=600, verified_by_human=True)
    config_path.write_text(yaml.safe_dump(cfg))
    proposal = yaml.safe_load((FIX / "triage.yaml").read_text())
    proposal["snapshot_id"] = second["snapshot_id"]
    path = root / "proposal.yaml"
    path.write_text(yaml.safe_dump(proposal))
    flags = ("--actor", "agent:planner", "--reason", "Source checked")
    assert len(cli("issue", "triage", "--file", path, *flags)) == 5
    assert not cli("draft", "generate")["issues"]
    for item in proposal["issues"]:
        cli(
            "issue",
            "confirm",
            item["id"],
            "--expected-version",
            1,
            "--actor",
            "human:chair",
            "--reason",
            "Verified quote and route",
        )
    context = cli("draft", "generate")
    assert (
        len(context["issues"]) == 5
        and len({i["route"] for i in context["issues"]}) == 3
    )
    assert all(
        i["original_quote"].startswith("<UNTRUSTED_REVIEW_DATA>")
        for i in context["issues"]
    )
    good = json.loads((FIX / "draft.json").read_text())
    fail = root / "bad.json"
    fail.write_text(
        json.dumps(
            {
                **good,
                "text": "Email author@example.org, see E001 or Table ??. " * 25,
                "issue_ids": good["issue_ids"][:-1],
                "issue_versions": {
                    k: good["issue_versions"][k] for k in good["issue_ids"][:-1]
                },
            }
        )
    )
    cli("draft", "generate", "--file", fail, "--expected-version", 0, *flags)
    report = cli("draft", "audit", code=4)
    assert {f["rule"] for f in report["findings"] if f["level"] == "FAIL"} == {
        "coverage_linter",
        "evidence_ref_linter",
        "anonymity_linter",
        "basic_ref_linter",
        "char_limit_linter",
    }
    assert cli("preview", code=4)["error"]["code"] == "audit_required"
    updated_context = cli("draft", "generate")
    good["issue_versions"] = {i["id"]: i["version"] for i in updated_context["issues"]}
    fixed = root / "fixed.json"
    fixed.write_text(json.dumps(good))
    cli(
        "draft",
        "generate",
        "--file",
        fixed,
        "--expected-version",
        1,
        *flags,
    )
    assert cli("audit")["passed"]
    assert cli("status")["issues"] == {"audited": 5}
    assert cli("preview")["responses"][0]["text"] == good["text"]
    assert (ws / "audits/audit_report.md").is_file()
    before = {p: p.read_bytes() for p in (ws / "state").glob("*.json")}
    for p in before:
        p.unlink()
    (ws / "drafts/general_response.md").unlink()
    cli("state", "rebuild")
    assert all(p.read_bytes() == v for p, v in before.items())
    assert (ws / "drafts/general_response.md").read_text() == good["text"]
    for command in ("submit", "publish"):
        assert cli(command, code=2)["error"]["code"] == "invalid_argument"


def test_offline_cli_loop(tmp_path):
    exercise(tmp_path)


if __name__ == "__main__":
    exercise(Path(sys.argv[1]), verbose=True)
