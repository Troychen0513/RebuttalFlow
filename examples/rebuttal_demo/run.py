"""Replay the synthetic, text-only case in a fresh project. Never sends a note."""

import argparse
import hashlib
import json
import os
import random
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml
from experiment import FIXED, METRICS, SEEDS
from roles import HERE, measurements

from rebuttalflow.controller.evidence_ctrl import EvidenceController
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.reviews import Reviews
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.models.claim import Claim
from rebuttalflow.orchestrator.review_flow import review_block
from rebuttalflow.orchestrator.task_flow import TaskFlow
from rebuttalflow.orchestrator.workflow import WorkflowRunner

FORUM = "OFFLINE-DEMO-NOT-A-SUBMISSION"
AUTHOR = Intent("agent:demo", "Replay the fictional reviewer exercise")
FIXTURE = Intent(
    "human:demo-fixture", "Simulated attestation for this offline fixture only"
)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def save(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def setup(project, root, reviews, designs):
    project.init()
    cfg = project.validate_config().model_dump(mode="json")
    worker = root / "offline-worker"
    worker.write_text(
        "#!/bin/sh\nexec "
        + shlex.join([sys.executable, "-I", str(root / "fixture/roles.py")])
        + ' "$@"\n'
    )
    worker.chmod(0o700)
    cfg["agents"].update(
        default_adapter="mock",
        binaries={"mock": str(worker)},
        allowed_binaries=[str(worker)],
    )
    cfg["venue"].update(
        name="Fictional workshop", character_limit=9500, verified_by_human=True
    )
    cfg["paths"].update(code_root="experiment-code")
    targets, notes, invitations = {}, [], []
    for reviewer, comments in reviews.items():
        inv = f"OfflineDemo/{reviewer}/-/Reply"
        targets[reviewer] = {
            "invitation": inv,
            "note_type": "Rebuttal",
            "content_field": "rebuttal",
            "signatures": ["Demo/Authors"],
            "readers": ["Demo/Reviewers"],
            "writers": ["Demo/Authors"],
        }
        invitations.append(
            {
                "id": inv,
                "edit": {
                    "note": {
                        "content": {
                            "rebuttal": {"value": {"param": {"maxLength": 9500}}}
                        }
                    }
                },
            }
        )
        notes.append(
            {
                "id": "DEMO-" + reviewer,
                "signatures": [reviewer],
                "forum": FORUM,
                "content": {"questions": {"value": [c["quote"] for c in comments]}},
            }
        )
    # Approval checks the canonical API origin even for dry-run. Ingestion
    # always uses forum.json; the demo exposes no live-submit option.
    cfg["openreview"].update(forum_id=FORUM, targets=targets)
    (root / ".rebuttal/config.yaml").write_text(yaml.safe_dump(cfg))
    save(
        root / "forum.json",
        {
            "forum": {
                "id": FORUM,
                "content": {"title": {"value": "A fictional scene-matching study"}},
            },
            "reviews": notes,
            "discussion": [],
            "invitations": invitations,
        },
    )

    code = root / "experiment-code"
    code.mkdir()
    shutil.copyfile(HERE / "experiment.py", code / "experiment.py")
    save(code / "designs.json", designs)
    samples = {}
    for seed in SEEDS:
        rng = random.Random(seed)
        samples[seed] = [rng.random() for _ in range(256)]
    save(code / "draws.json", samples)
    # Isolate the fixture repo from the calling shell's index, identity and hooks.
    git_env = {
        "PATH": os.environ["PATH"],
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_DATE": "2000-01-01T00:00:00Z",
        "GIT_COMMITTER_DATE": "2000-01-01T00:00:00Z",
    }
    for args in (
        ["init", "-q", "--template="],
        ["config", "core.hooksPath", os.devnull],
        ["add", "--force", "experiment.py", "designs.json", "draws.json"],
        [
            "-c",
            "user.name=Demo",
            "-c",
            "user.email=demo@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            "Lock the toy simulator and paired inputs",
        ],
    ):
        subprocess.run(["git", *args], cwd=code, env=git_env, check=True)
    return digest((code / "draws.json").read_bytes())


def advance(flow, **options):
    try:
        flow.execute(**options)
    except StateError as exc:
        if exc.exit_code != 5:
            raise
    return flow.ctrl.view()


def plan_tasks(flow, root, designs, checksum):
    state = advance(flow, local=root / "forum.json", response_only=True)
    require(
        state.research.workflow.stage == "confirm", state.research.workflow.next_action
    )
    for i in state.issues.items.values():
        Reviews(flow.p).confirm(i.id, i.version, FIXTURE.actor, FIXTURE.reason)
    state = advance(flow, resume=True)
    require(
        state.research.workflow.stage == "planning", state.research.workflow.next_action
    )
    tasks = TaskFlow(flow.p)
    for t in state.tasks.items.values():
        key = state.issues.items[t.linked_issue_ids[0]].cluster
        d = designs[key]
        path = root / ".rebuttal/tasks" / t.task_id / "task_spec.yaml"
        spec = yaml.safe_load(path.read_text())
        spec.update(
            title=key,
            objective=d["question"],
            hypothesis=d["hypothesis"],
            protocol={
                "dataset": {
                    "name": "toy paired draws",
                    "version": "v1",
                    "checksum": checksum,
                },
                "baselines": d["arms"],
                "variables": d["conditions"],
                "seeds": SEEDS,
                "metrics": METRICS.get(d["metric"], [d["metric"]]),
                "fixed_variables": FIXED,
            },
            acceptance_criteria=[
                "Report every arm, condition and seed, including reversals."
            ],
            budget={
                "gpu_count": 0,
                "max_gpu_hours": 0,
                "max_gpu_memory_gb": 0,
                "max_wall_time_minutes": 1,
                "max_retries": 0,
            },
        )
        spec["code"].update(entrypoint=key + ".py", allowed_edit_paths=[key + ".py"])
        path.write_text(yaml.safe_dump(spec))
        tasks.approve(t, FIXTURE)


def collect_evidence(flow, root, designs):
    ec = EvidenceController(flow.p)
    runs = []
    for _ in range(2 * len(designs) + 1):
        s = advance(flow, resume=True)
        stage = s.research.workflow.stage
        if stage == "preview":
            require(len(runs) == len(designs), "Missing experiments")
            return runs
        if stage == "evidence":
            [e] = [e for e in s.research.evidence.values() if not e.human_verified]
            t = s.tasks.items[e.task_id]
            [rid] = e.source_run_ids
            run = s.runs.items[rid]
            data = (root / ".rebuttal/runs" / rid / "metrics.json").read_bytes()
            rows = json.loads(data)["observations"]
            expected = (
                len(t.protocol.baselines)
                * len(t.protocol.variables)
                * len(t.protocol.seeds)
            )
            require(
                e.validation_status == "validated"
                and e.validation_report["coverage"]
                and run.status == "succeeded"
                and run.protocol_hash == t.protocol_hash
                and run.gpu_hours == 0
                and digest(data) == run.metrics_sha256
                and len(rows) == expected,
                f"Incomplete or altered simulation: {t.task_id}",
            )
            ec.verify(e.evidence_id, e.version, FIXTURE)
            runs.append(
                {
                    "plan": t.title,
                    "task": t.task_id,
                    "issues": t.linked_issue_ids,
                    "evidence": e.evidence_id,
                    "run": rid,
                    "metrics_sha256": run.metrics_sha256,
                    "protocol_hash": t.protocol_hash,
                    "observations": len(rows),
                }
            )
        elif stage == "claims":
            [e] = [
                e
                for e in s.research.evidence.values()
                if "C" + e.evidence_id[1:] not in s.research.claims
            ]
            d = designs[s.tasks.items[e.task_id].title]
            observed = measurements(e.model_dump(), d["metric"])
            claim = Claim(
                claim_id="C" + e.evidence_id[1:],
                statement=(
                    "Simulation only. "
                    + d["finding"].format_map(observed)
                    + " Registered means ("
                    + d["metric"]
                    + "): "
                    + "; ".join(f"{key}={value:.3f}" for key, value in observed.items())
                ),
                paper_location="Response only",
                claim_type="empirical",
                supporting_evidence_ids=[e.evidence_id],
                confidence_status="Synthetic comparison; no inference about a real model",
            )
            rec = ec.mapping(claim, 0, AUTHOR)
            ec.confirm(rec.claim_id, rec.version, FIXTURE)
        else:
            raise RuntimeError(f"Unexpected {stage}: {s.research.workflow.next_action}")
    raise RuntimeError("Workflow never reached preview")


def cli(root, *args):
    binary = Path(sys.executable).with_name("rebuttal")
    proc = subprocess.run(
        [
            str(binary) if binary.is_file() else "rebuttal",
            "--project-dir",
            str(root),
            "--json",
            *args,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode:
        raise RuntimeError(f"rebuttal {args[0]}: {proc.stderr or proc.stdout}")
    return json.loads(proc.stdout)


def export(flow, root, reviewers, runs):
    out = root / "deliverables"
    out.mkdir()
    before_review = flow.ctrl.view()
    for block in reviewers:
        (out / f"{block}-v1.md").write_text(before_review.outer.drafts[block].text)
        result = review_block(flow.p, block, 1, 2, AUTHOR)
        require(
            result["verdict"] == "accept" and result["passed"],
            f"Editorial review failed: {block}",
        )
    preview = cli(root, "preview")
    require(preview["forum_id"] == FORUM, "Unexpected submission target")
    save(out / "preview.json", preview)
    s = flow.ctrl.view()
    require(
        not s.research.builds and s.research.workflow.response_only,
        "Expected response-only mode",
    )
    history = [
        c.model_dump(
            include={
                "block_id",
                "version",
                "verdict",
                "coverage",
                "evidence",
                "feedback",
                "tone_and_limits",
                "content_hash",
            }
        )
        for c in s.outer.critiques
    ]
    save(out / "critiques.json", history)
    for block in reviewers:
        versions = [
            (c["version"], c["verdict"]) for c in history if c["block_id"] == block
        ]
        require(
            versions == [(1, "revise"), (2, "accept")], f"Missing revision for {block}"
        )
        aid = cli(
            root,
            "approval",
            "create",
            "--block",
            block,
            "--actor",
            FIXTURE.actor,
            "--reason",
            FIXTURE.reason,
        )["approval_id"]
        log = root / ".rebuttal/state/events.jsonl"
        before = log.read_bytes()
        result = cli(root, "submit", "--approval", aid, "--dry-run")
        note = result["payload"]["note"]
        body = note["content"]["rebuttal"]["value"]
        response = next(r for r in preview["responses"] if r["target"] == block)
        ticket = flow.ctrl.view().approvals.items[aid]
        require(
            before == log.read_bytes()
            and result["dry_run"]
            and result["pdf_hash"] is None
            and note["forum"] == FORUM
            and note["replyto"] == "DEMO-" + block
            and body == response["text"]
            and digest(body.encode()) == result["content_hash"]
            and not ticket.used
            and ticket.status == "ready"
            and not ticket.published_note_id,
            f"Dry-run mismatch: {block}",
        )
        (out / f"{block}-final.md").write_text(body, encoding="utf-8")
        save(out / f"{block}-dry-run.json", result)
    s = flow.ctrl.view()
    save(
        out / "verification.json",
        {
            "simulation": True,
            "issues": len(s.issues.items),
            "runs": runs,
            "observations": sum(r["observations"] for r in runs),
            "claims": len(s.research.claims),
            "reviews": len(history),
            "pdf_builds": len(s.research.builds),
            "approvals": len(s.approvals.items),
            "consumed": sum(t.used for t in s.approvals.items.values()),
            "published": sum(
                bool(t.published_note_id) for t in s.approvals.items.values()
            ),
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        help="New or empty directory (default: a fresh temp directory)",
    )
    dest = parser.parse_args().output
    root = (
        dest.expanduser().resolve()
        if dest
        else Path(tempfile.mkdtemp(prefix="rebuttal-demo-")).resolve()
    )
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        parser.error(f"Refusing to overwrite a nonempty directory or file: {root}")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    print("Offline project:", root, flush=True)
    # Keep the dispatched roles and their inputs with the run, independent of
    # later edits to the checkout.
    fixture = root / "fixture"
    fixture.mkdir()
    for name in ("roles.py", "designs.yaml", "reviews.yaml"):
        shutil.copyfile(HERE / name, fixture / name)
    designs = yaml.safe_load((fixture / "designs.yaml").read_text())
    reviews = yaml.safe_load((fixture / "reviews.yaml").read_text())
    project = Project(root)
    checksum = setup(project, root, reviews, designs)
    flow = WorkflowRunner(project, AUTHOR)
    plan_tasks(flow, root, designs, checksum)
    print(
        "Running locked CPU experiments and verifying synthetic evidence...", flush=True
    )
    runs = collect_evidence(flow, root, designs)
    print(
        "Reviewing responses, binding fixture approvals and checking dry-runs...",
        flush=True,
    )
    export(flow, root, reviews, runs)
    print("Verified; no submission. Results:", root / "deliverables")
    print("Read the first reviewer's reply:", root / "deliverables/R1-final.md")
    print("See why the draft changed:", root / "deliverables/critiques.json")


if __name__ == "__main__":
    main()
