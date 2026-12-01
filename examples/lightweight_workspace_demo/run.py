"""Run an offline synthetic week through installed CLI or real MCP stdio. Never publishes."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from time import monotonic

import yaml

from rebuttalflow.models.rehearsal import DEMO_ACTOR, DEMO_FORUM

HERE = Path(__file__).resolve().parent
SCENARIO = json.loads((HERE / "scenario.json").read_text())
HUMAN = ["--actor", DEMO_ACTOR, "--reason", "Offline fixture decision"]
AGENT = ["--actor", "agent:fixture", "--reason", "Synthetic proposal"]


class Driver:
    def __init__(self, root, via):
        self.root = root
        self.via = via
        self.bin = [
            str(Path(sys.executable).with_name("rebuttal")),
            "--project-dir",
            str(root),
            "--json",
        ]
        self.worker = None
        self.seq = 0
        self.tools = []

    def file(self, name, value):
        path = self.root / name
        path.write_text(
            value if isinstance(value, str) else json.dumps(value, indent=2)
        )
        return str(path)

    def cli(self, *args, code=0):
        result = subprocess.run(
            [*self.bin, *map(str, args)],
            check=False,
            capture_output=True,
            text=True,
            timeout=20,
        )
        if result.returncode != code:
            raise RuntimeError(
                f"{args[:2]} expected {code}, got {result.returncode}: {result.stdout or result.stderr}"
            )
        return json.loads(result.stdout or result.stderr)

    def rpc(self, method, params):
        if self.worker is None:
            self.worker = subprocess.Popen(
                [*self.bin, "mcp", "serve"],
                text=True,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
            )
            self.rpc(
                "initialize",
                {
                    "protocolVersion": "2025-03-26",
                    "clientInfo": {"name": "offline-rehearsal", "version": "1"},
                    "capabilities": {},
                },
            )
            self.worker.stdin.write(
                json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})
                + "\n"
            )
        self.seq += 1
        self.worker.stdin.write(
            json.dumps(
                {"jsonrpc": "2.0", "id": self.seq, "method": method, "params": params}
            )
            + "\n"
        )
        self.worker.stdin.flush()
        reply = json.loads(self.worker.stdout.readline())
        assert reply["id"] == self.seq, reply
        return reply["result"]

    def close(self):
        if self.worker is not None:
            self.worker.stdin.close()
            self.worker.wait(timeout=10)
            self.worker.stdout.close()
            assert self.worker.returncode == 0
            self.worker = None

    def tool(self, name, args, cli, code=0):
        if self.via == "cli":
            return self.cli(*cli, code=code)
        result = self.rpc("tools/call", {"name": name, "arguments": args})
        assert not result.get("isError"), (name, result)
        self.tools.append(name)
        return json.loads(result["content"][0]["text"])

    def plan(self, **data):
        return self.tool(
            "propose_plan",
            data,
            ["plan", "propose", "--file", self.file("plan.json", data)],
        )

    def status(self):
        return self.tool("project_status", {}, ["status"])

    def edit(self, mid, issue, sid, summary):
        return self.tool(
            "record_manuscript_change",
            {
                "change_id": mid,
                "issue_ids": [issue],
                "strategy_ids": [sid],
                "summary": summary,
                "base": "HEAD",
            },
            [
                "manuscript",
                "sync",
                mid,
                "--summary",
                summary,
                "--issue",
                issue,
                "--strategy",
                sid,
                "--base",
                "HEAD",
                "--actor",
                "agent:fixture",
            ],
        )

    def result(self, path, ids, kind, impacts):
        data = {
            "path": path,
            "issue_ids": ids,
            "provenance_kind": kind,
            "claim_impacts": impacts,
            "environment_note": "Synthetic lab fixture",
        }
        cmd = [
            "evidence",
            "import",
            "--file",
            self.root / path,
            "--provenance-kind",
            kind,
            "--actor",
            "agent:fixture",
            "--environment-note",
            data["environment_note"],
            "--claim-impacts",
            self.file("impacts.json", impacts),
        ]
        for key in ids:
            cmd.extend(["--issue", key])
        row = self.tool("record_external_result", data, cmd)
        return row.get("evidence", row)["evidence_id"]

    def draft(self, r, sid, evidence, changes, text, *, negative=False):
        issues = self.tool(
            "list_issues", {"reviewer": r}, ["issue", "list", "--reviewer", r]
        )
        existing = self.cli("draft", "generate")["block_versions"].get(r, 0)
        args = {
            "block_id": r,
            "target_reviewer": r,
            "issue_ids": [i["id"] for i in issues],
            "issue_versions": {i["id"]: i["version"] for i in issues},
            "strategy_ids": sid,
            "evidence_ids": evidence,
            "manuscript_change_ids": changes,
            "text": text,
        }
        if negative:
            args["claim_ids"] = ["C001"]
        else:
            args["no_evidence_reason"] = "The shuffled control was not measured."
        return self.tool(
            "propose_response_update",
            {"draft": args, "expected_version": existing},
            [
                "draft",
                "generate",
                "--file",
                self.file("reply.json", args),
                "--expected-version",
                existing,
                *AGENT,
            ],
        )

    def audit(self, passed):
        value = self.tool("run_audit", {}, ["audit"], 0 if passed else 4)
        assert value["passed"] == passed, value
        return value


def run(d):
    root, case = d.root, SCENARIO
    start = monotonic()
    d.cli("init")
    d.cli("setup", "codex", "--write")
    cfgfile = root / ".rebuttal/config.yaml"
    cfg = yaml.safe_load(cfgfile.read_text())
    cfg["paths"]["paper_root"] = "paper"
    (root / "paper").mkdir()
    paper = root / "paper/main.tex"
    paper.write_text("Synthetic note. Ordered control score 4.\n")

    def git(*args):
        subprocess.run(
            ["git", "-C", str(paper.parent), *args], check=True, capture_output=True
        )

    git("init", "-q")
    git("add", "main.tex")
    git(
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "-qm",
        "Synthetic base",
    )
    invitation = "Synthetic/Authors/-/Rebuttal"
    cfg["openreview"].update(
        forum_id=DEMO_FORUM,
        targets={
            r: {
                "note_type": "Rebuttal",
                "invitation": invitation,
                "content_field": "rebuttal",
                "signatures": ["Synthetic/Authors"],
                "readers": ["Synthetic"],
                "writers": ["Synthetic/Authors"],
            }
            for r in ("R1", "R2", "R3")
        },
    )
    cfg["venue"].update(character_limit=3000, verified_by_human=True)
    critic = str(HERE / "critic.py")
    cfg["agents"].update(
        default_adapter="mock",
        binaries={**cfg["agents"]["binaries"], "mock": critic},
        allowed_binaries=[*cfg["agents"]["allowed_binaries"], critic],
    )
    cfgfile.write_text(yaml.safe_dump(cfg))
    d.cli(
        "project",
        "update",
        "--file",
        d.file("metadata.json", {"paper_title": case["title"]}),
        "--expected-version",
        "1",
        *HUMAN,
    )
    d.status()
    setup_seconds = monotonic() - start
    notes = [
        {
            "id": "note-" + r,
            "signatures": [r],
            "content": {"review": " ".join(i[2] for i in case["issues"] if i[1] == r)},
        }
        for r in ("R1", "R2", "R3")
    ]
    source = {
        "forum": {"id": DEMO_FORUM},
        "reviews": notes,
        "invitations": [
            {
                "id": invitation,
                "edit": {
                    "note": {
                        "content": {
                            "rebuttal": {"value": {"param": {"maxLength": 3000}}}
                        }
                    }
                },
            }
        ],
        "discussion": [],
    }

    def snapshot():
        return d.cli("review", "fetch", "--local", d.file("reviews.json", source))[
            "snapshot_id"
        ]

    issues = [
        {
            "id": k,
            "source_note_id": "note-" + r,
            "review_id": r,
            "original_quote": quote,
            "concern": quote,
            "summary": sid,
            "type": typ,
            "route": typ if typ in {"empirical", "writing"} else "clarification",
            "response_strategy": case["strategies"][sid],
        }
        for k, r, quote, sid, typ in case["issues"]
    ]
    plans = {
        key: {
            "strategy_id": key,
            "issue_ids": [k for k, _, _, s, _ in case["issues"] if s == key],
            "strategy_type": kind,
            "rationale": "Respond using " + kind,
            "expected_outcome": "Scope the synthetic claim",
        }
        for key, kind in case["strategies"].items()
    }
    plans["Appendix"]["existing_evidence_refs"] = ["Appendix A, ordered control"]
    plans["Analysis"]["cluster_id"] = "Robustness"
    ids = plans["Analysis"]["issue_ids"]
    d.plan(
        snapshot_id=snapshot(),
        issues=issues,
        clusters=[
            {
                "cluster_id": "Robustness",
                "title": "Order and stability",
                "summary": "Shared noise and seed controls",
                "issue_ids": ids,
            }
        ],
        strategies=list(plans.values()),
    )
    before = d.status()
    d.close()
    assert before == d.status()
    notes[1]["content"]["review"] += " Please distinguish k from the seed index."
    snap = snapshot()
    changed = {
        x["entity_id"] for x in d.cli("stale")["items"] if x["entity_type"] == "issue"
    }
    assert changed == {i["id"] for i in issues if i["review_id"] == "R2"}, changed
    d.plan(
        snapshot_id=snap,
        issues=[{**i, "expected_version": 1} for i in issues if i["id"] in changed],
    )
    d.cli("plan", "confirm", "--all-proposed", *HUMAN)
    d.cli(
        "claim",
        "register",
        "--file",
        d.file(
            "claim.json",
            {
                "claim_id": "C001",
                "statement": "Ordering gains persist under shuffle.",
                "paper_location": "Results",
                "claim_type": "empirical",
                "confidence_status": "hypothesis",
            },
        ),
        "--expected-version",
        "0",
        *AGENT,
    )
    d.file("appendix.md", case["appendix"])
    appendix = d.result("appendix.md", ["R1-Q2"], "manuscript_existing", {})
    paper.write_text(
        paper.read_text() + "Here k is the neighbor count, not the seed.\n"
    )
    d.edit("M1", "R2-Q1", "Notation", "Defined the neighbor count.")

    def disposition(iid):
        pin = d.cli("issue", "show", iid)["version"]
        d.cli(
            "issue",
            "disposition",
            iid,
            "limitation_acknowledged",
            "--expected-version",
            pin,
            "--actor",
            DEMO_ACTOR,
            "--reason",
            case["limitation"],
        )

    disposition("R2-Q2")
    old = "The ordered control scores 4. The shuffled control was not measured."
    d.draft("R1", ["Appendix", "Analysis"], [appendix], [], old)
    d.draft(
        "R2",
        ["Notation", "Scale", "Analysis"],
        [],
        ["M1"],
        "We define k as the neighbor count. "
        + case["limitation"]
        + " The shuffled control was not measured.",
    )
    d.draft("R3", ["Analysis"], [], [], "The shuffled control was not measured.")
    d.audit(True)
    d.cli("draft", "review", "R1", "--start-version", "1")
    aid = d.cli("approval", "create", "--block", "R1", *HUMAN)["approval_id"]
    assert d.cli("submit", "--approval", aid, "--dry-run")["dry_run"]
    path = root / ".rebuttal/drafts/reviewer_R1.md"
    original = path.read_bytes()
    path.write_bytes(original.replace(b"4", b"9", 1))
    assert d.cli("submit", "--approval", aid, "--dry-run", code=5)["error"]
    path.write_bytes(original)
    paper.write_text(
        paper.read_text() + "Appendix A now labels ordered conditions explicitly.\n"
    )
    d.edit("M2", "R1-Q2", "Appendix", "Label the ordered condition in the table.")
    assert d.cli("submit", "--approval", aid, "--dry-run", code=5)["error"]
    assert any(
        x["entity_id"] == "R1" and x["reason"] == "manuscript_changed"
        for x in d.cli("stale")["items"]
    )
    d.draft("R1", ["Appendix", "Analysis"], [appendix], ["M2"], old)
    d.file("cluster.csv", case["external_csv"])
    eid = d.result("cluster.csv", ids, "external_import", {"C001": "refutes"})
    impact = d.tool(
        "evaluate_impact",
        {"entity_type": "evidence", "entity_id": eid},
        ["impact", "evidence", eid],
    )
    assert set(impact["affected_reviewers"]) == {"R1", "R2", "R3"}
    assert d.status()["pending_decisions"]
    d.cli("evidence", "verify", eid, "--expected-version", "1", *HUMAN)
    new = {
        **plans["Analysis"],
        "strategy_id": "Qualified",
        "strategy_type": "limitation",
        "supersedes_strategy_id": "Analysis",
    }
    d.plan(strategies=[new])
    adapt = {
        "reevaluation_id": "Pivot",
        "strategy_id": "Analysis",
        "strategy_version": 2,
        "trigger_evidence_ids": [eid],
        "claim_impacts": {"C001": "refutes"},
        "verdict": "needs_strategy_pivot",
        "proposed_strategy_id": "Qualified",
        "rationale": case["reversal"],
    }
    d.tool(
        "propose_adaptation",
        {"proposal": adapt},
        ["adapt", "propose", "--file", d.file("adapt.json", adapt), *AGENT],
    )
    d.cli("adapt", "confirm", "Pivot", "--expected-version", "1", *HUMAN)
    claim = d.cli("claim", "list")[0]
    assert claim["contradicting_evidence_ids"] == [eid]
    d.cli("claim", "confirm", "C001", "--expected-version", claim["version"], *HUMAN)
    for iid in ids:
        pin = d.cli("issue", "show", iid)["version"]
        d.cli(
            "issue",
            "disposition",
            iid,
            "limitation_acknowledged",
            "--actor",
            DEMO_ACTOR,
            "--reason",
            case["reversal"],
            "--expected-version",
            pin,
        )
    d.draft(
        "R1",
        ["Qualified", "Appendix"],
        [appendix, eid],
        ["M2"],
        "The ordered score is 4. " + case["reversal"],
        negative=True,
    )
    blocked = d.audit(False)
    assert any(
        f["rule"] == "cross_reviewer_drift" and f["target"] == "R3"
        for f in blocked["findings"]
    )
    assert d.cli("export", code=4)["error"]["code"] == "export_blocked"
    d.draft("R3", ["Qualified"], [eid], [], case["reversal"], negative=True)
    d.draft(
        "R2",
        ["Qualified", "Scale", "Notation"],
        [eid],
        ["M1"],
        "We define k as the neighbor count. "
        + case["reversal"]
        + " "
        + case["limitation"],
        negative=True,
    )
    d.audit(True)
    d.cli("audit")
    exported = d.cli("export")
    final = d.status()
    return {
        "synthetic": True,
        "via": d.via,
        "model_calls": 0,
        "sent_to_openreview": False,
        "injections": [
            "session_restart",
            "review_change",
            "manuscript_change",
            "draft_tamper",
            "negative_result",
        ],
        "affected_reviewers": impact["affected_reviewers"],
        "drift_blocked": True,
        "clean_audit": True,
        "fully_covered": final["progress"]["replies"]["covered_issues"],
        "files": exported["files"],
        "fixture_setup_seconds": setup_seconds,
        "offline_elapsed_seconds": monotonic() - start,
        "mcp_calls": d.tools,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--via", choices=["cli", "mcp"], default="mcp")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    dest = (
        args.output.resolve()
        if args.output
        else Path(tempfile.mkdtemp(prefix="rf-synthetic-"))
    )
    dest.mkdir(exist_ok=True, parents=True)
    if any(dest.iterdir()):
        parser.error("Output must be empty; no existing project may be reused")
    driver = Driver(dest, args.via)
    try:
        result = run(driver)
        driver.file("rehearsal.json", result)
        print(json.dumps({"output": str(dest), **result}, indent=2))
    finally:
        driver.close()
