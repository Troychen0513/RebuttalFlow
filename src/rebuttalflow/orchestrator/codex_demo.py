"""Bounded, synthetic-only driver over the ordinary workflow and publication preflight."""

import hashlib
import json
import subprocess
import tempfile
from collections.abc import Callable
from importlib.resources import files
from pathlib import Path
from typing import Any

import yaml

from rebuttalflow.adapters.claude_json import AUTH_HINT
from rebuttalflow.adapters.claude_json import preflight as claude_preflight
from rebuttalflow.adapters.codex_json import preflight
from rebuttalflow.controller.approval_ctrl import Approvals
from rebuttalflow.controller.evidence_ctrl import EvidenceController
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.reviews import Reviews
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.inner_loop.isolation import git
from rebuttalflow.models.claim import Claim
from rebuttalflow.models.config import PROPOSAL_BINARIES, PROPOSAL_LABELS, ProposalAgent
from rebuttalflow.models.rehearsal import DEMO_ACTOR, DEMO_FORUM, Study
from rebuttalflow.models.task import Dataset, ProtocolSpec
from rebuttalflow.orchestrator.review_flow import review_block
from rebuttalflow.orchestrator.task_flow import TaskFlow
from rebuttalflow.orchestrator.workflow import WorkflowRunner
from rebuttalflow.outer_loop.linters import check, preview

FIXTURE = Intent(
    DEMO_ACTOR,
    "Synthetic rehearsal gate only; not a human endorsement or authorization to post.",
)


def comments() -> dict[str, list[str]]:
    result: dict[str, list[str]] = json.loads(
        files(__package__).joinpath("demo_comments.json").read_text(encoding="utf-8")
    )
    return result


def save(path: Path, data: object) -> None:
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def fail(root: Path, reason: str, code: int = 4) -> StateError:
    return StateError(
        "rehearsal_failed",
        str(root),
        reason,
        "Inspect the preserved workspace and dispatch logs; start a new rehearsal in a fresh directory.",
        code,
    )


def configure(project: Project, root: Path, adapter: ProposalAgent) -> Path:
    project.init()
    (root / "experiment-code").mkdir()
    config = project.validate_config().model_dump(mode="json")
    targets, notes, invitations = {}, [], []
    for reviewer, qs in comments().items():
        invitation = f"OfflineFixture/{reviewer}/-/Reply"
        targets[reviewer] = {
            "note_type": "Rebuttal",
            "content_field": "rebuttal",
            "invitation": invitation,
            "signatures": ["Fixture/Authors"],
            "writers": ["Fixture/Authors"],
            "readers": ["Fixture/Reviewers"],
        }
        notes.append(
            {
                "id": "fixture-" + reviewer,
                "forum": DEMO_FORUM,
                "signatures": [reviewer],
                "content": {"questions": {"value": qs}},
            }
        )
        invitations.append(
            {
                "id": invitation,
                "edit": {
                    "note": {
                        "content": {
                            "rebuttal": {"value": {"param": {"maxLength": 9500}}}
                        }
                    }
                },
            }
        )
    config["openreview"].update(forum_id=DEMO_FORUM, targets=targets)
    config["venue"].update(
        name="Synthetic fixture", character_limit=9500, verified_by_human=True
    )
    config["agents"].update(
        default_adapter=adapter,
        worker_mode="synthetic_rehearsal",
        binaries={adapter: PROPOSAL_BINARIES[adapter]},
        allowed_binaries=[PROPOSAL_BINARIES[adapter]],
        timeout_seconds=360,
    )
    config["paths"]["code_root"] = "experiment-code"
    (project.workspace.root / "config.yaml").write_text(
        yaml.safe_dump(config), encoding="utf-8"
    )
    local = root / "forum.json"
    save(
        local,
        {
            "forum": {
                "id": DEMO_FORUM,
                "content": {"title": {"value": "Fictional scene-matching study"}},
            },
            "reviews": notes,
            "discussion": [],
            "invitations": invitations,
        },
    )
    return local


def lock_plans(flow: WorkflowRunner, root: Path, study: Study) -> None:
    s = flow.ctrl.view()
    designs = {p.key: p for p in study.plans}
    repo = root / "experiment-code"
    (repo / "collector.py").write_bytes(
        files("rebuttalflow.inner_loop.runner")
        .joinpath("demo_collector.py")
        .read_bytes()
    )
    tasks = TaskFlow(flow.p)
    for n, t in enumerate(s.tasks.items.values()):
        key = s.issues.items[t.linked_issue_ids[0]].cluster
        if key not in designs or key is None:
            raise fail(root, "Unplanned empirical task")
        p = designs[key]
        if any(
            s.issues.items[i].response_strategy != p.model_dump_json()
            for i in t.linked_issue_ids
        ):
            raise fail(root, "Archived plan differs from the confirmed triage proposal")
        # Procedural dataset: hash the frozen generator specification, not a nonexistent data file.
        proto = ProtocolSpec(
            dataset=Dataset(
                name="Synthetic generator: " + key,
                version="1",
                checksum="sha256:"
                + hashlib.sha256(p.model_dump_json().encode()).hexdigest(),
            ),
            baselines=p.arms,
            variables=p.conditions,
            metrics=p.metrics,
            seeds=p.seeds,
            fixed_variables=["paired examples within seed", "precision=fp64"],
        )
        entry = f"run_{n}.py"
        (repo / entry).write_text(
            "from collector import collect\ncollect("
            + repr(proto.model_dump(mode="json"))
            + ")\n"
        )
        path = flow.p.workspace.root / "tasks" / t.task_id / "task_spec.yaml"
        spec = yaml.safe_load(path.read_text())
        spec.update(
            title=key,
            objective=p.design,
            hypothesis=p.hypothesis,
            protocol=proto.model_dump(mode="json"),
            acceptance_criteria=[
                "Report every planned cell including null and contrary outcomes."
            ],
            budget={
                "gpu_count": 0,
                "max_gpu_hours": 0,
                "max_gpu_memory_gb": 0,
                "max_wall_time_minutes": 2,
                "max_retries": 0,
            },
        )
        spec["code"].update(entrypoint=entry, allowed_edit_paths=["algorithm.py"])
        path.write_text(yaml.safe_dump(spec))
    git(repo, "init", "-q", "--template=")
    git(repo, "add", "-f", ".")
    git(
        repo,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-qm",
        "Freeze synthetic protocols and trusted collector",
    )
    for t in s.tasks.items.values():
        tasks.approve(t, FIXTURE)


def run_demo(
    destination: Path | None,
    dry: bool,
    submit_preview: Callable[[Project, str], dict[str, Any]],
    progress: Callable[[str], None],
    *,
    adapter: ProposalAgent = "codex",
) -> dict[str, Any]:
    if destination is not None and destination.exists():
        raise fail(
            destination,
            "Output must be a NEW directory; refusing to reuse any existing project.",
            2,
        )
    if dry:
        return {
            "dry_run": True,
            "forum": DEMO_FORUM,
            "adapter": adapter,
            "project": str(destination) if destination else None,
            "roles": ["planner", "coding", "author", "critic"],
            "response_only": True,
            "submit": "dry-run only",
        }
    try:
        if adapter == "claude_code":
            claude_preflight()
        else:
            preflight()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise StateError(
            f"{adapter}_unavailable",
            PROPOSAL_BINARIES[adapter],
            str(exc),
            AUTH_HINT
            if adapter == "claude_code"
            else "Use macOS and a current Codex CLI signed in with ChatGPT.",
            2,
        ) from exc
    if destination is None:
        root = Path(
            tempfile.mkdtemp(prefix=f"rebuttal-{PROPOSAL_BINARIES[adapter]}-demo-")
        ).resolve()
    else:
        root = destination.resolve()
        root.mkdir(mode=0o700, parents=True, exist_ok=False)
    label = PROPOSAL_LABELS[adapter]
    progress(f"{label} rehearsal: {root}")
    p = Project(root)
    local = configure(p, root, adapter)
    out = root / "deliverables"
    out.mkdir()
    flow = WorkflowRunner(
        p,
        Intent(
            f"agent:{PROPOSAL_BINARIES[adapter]}-demo", f"External {label} rehearsal"
        ),
    )
    exercise(flow, local, out, progress)
    return finish(flow, out, submit_preview, progress)


def exercise(
    flow: WorkflowRunner, local: Path, out: Path, progress: Callable[[str], None]
) -> None:
    p = flow.p
    root = p.workspace.project_dir
    ec = EvidenceController(p)
    for step in range(10):  # confirm + lock + 2 gates per task (max 3) + preview
        try:
            if step == 0:
                progress("Dispatching planner with the 23 synthetic review questions.")
                flow.execute(local=local, response_only=True)
            else:
                flow.execute(resume=True)
        except StateError as exc:
            if exc.exit_code != 5:
                raise
            s = flow.ctrl.view()
            stage = s.research.workflow.stage
            if stage == "confirm":
                for i in s.issues.items.values():
                    Reviews(p).confirm(i.id, i.version, FIXTURE.actor, FIXTURE.reason)
            elif stage == "planning":
                [planner] = [
                    d
                    for d in s.dispatches.items.values()
                    if d.role == "triage" and d.status == "succeeded"
                ]
                study = Study.model_validate_json(
                    (
                        Path(planner.context_bundle_path).parent / "answer.json"
                    ).read_bytes()
                )
                save(out / "designs.json", study.model_dump(mode="json"))
                lock_plans(flow, root, study)
                progress(
                    f"Locked {len(study.plans)} protocols; dispatching code and executing CPU experiments."
                )
            elif stage == "evidence":
                pending = [
                    e for e in s.research.evidence.values() if not e.human_verified
                ]
                if len(pending) != 1 or pending[0].validation_status != "validated":
                    raise fail(
                        root, "Expected one validated, unverified evidence record"
                    ) from exc
                ec.verify(pending[0].evidence_id, pending[0].version, FIXTURE)
            elif stage == "claims":
                unmapped = [
                    e
                    for e in s.research.evidence.values()
                    if "C" + e.evidence_id[1:] not in s.research.claims
                ]
                if len(unmapped) != 1:
                    raise fail(root, "Ambiguous claim mapping") from exc
                e = unmapped[0]
                summary = e.model_dump(mode="json")["metrics"]["summary"]
                claim = Claim(
                    claim_id="C" + e.evidence_id[1:],
                    statement=f"Descriptive three-seed toy means in {e.evidence_id}: "
                    + "; ".join(
                        f"{cell['baseline']}/{cell['variable']} {cell['metric']}={cell['mean']:.6g}"
                        for cell in summary
                    ),
                    paper_location="Response only",
                    claim_type="empirical",
                    supporting_evidence_ids=[e.evidence_id],
                    confidence_status="Synthetic observations; not real-paper performance",
                )
                rec = ec.mapping(claim, 0, flow.intent)
                ec.confirm(rec.claim_id, rec.version, FIXTURE)
            else:
                raise fail(root, f"{stage}: {exc.reason}", 5) from exc
        else:
            break
    else:
        raise fail(root, "Exceeded the bounded simulation workflow")
    export_evidence(p, out)


def export_evidence(p: Project, out: Path) -> None:
    with p.session(dry_run=True) as s:
        save(
            out / "evidence.json",
            {
                eid: {
                    "task": e.task_id,
                    "issue_ids": e.issue_ids,
                    "protocol_hash": e.protocol_hash,
                    "summary": e.metrics["summary"],
                    "runs": [
                        {
                            "run_id": rid,
                            "metrics_path": s.runs.items[rid].metrics_path,
                            "metrics_sha256": s.runs.items[rid].metrics_sha256,
                            "code_patch_sha256": s.runs.items[rid].code_patch_sha256,
                        }
                        for rid in e.source_run_ids
                    ],
                }
                for eid, e in s.research.evidence.items()
            },
        )


def finish(
    flow: WorkflowRunner,
    out: Path,
    submit_preview: Callable[[Project, str], dict[str, Any]],
    progress: Callable[[str], None],
) -> dict[str, Any]:
    p = flow.p
    root = p.workspace.project_dir
    s = flow.ctrl.view()
    blocks = sorted(comments())
    if (
        set(s.outer.drafts) != set(blocks)
        or not s.research.workflow.response_only
        or s.research.builds
    ):
        raise fail(root, "Expected one text-only letter per fictional reviewer")
    for block in blocks:
        (out / f"{block}-v1.md").write_bytes(s.outer.drafts[block].text.encode())
        progress(f"Independent Critic review: {block}")
        r = review_block(p, block, 1, 2, flow.intent)
        if r["verdict"] != "accept" or not r["passed"]:
            raise fail(
                root,
                f"{block}: not accepted after bounded review; no approvals issued.",
            )
    s = flow.ctrl.view()
    save(out / "critiques.json", [c.model_dump(mode="json") for c in s.outer.critiques])
    material = preview(p)
    save(out / "preview.json", material)
    for block in blocks:
        ticket = Approvals(p, check).create(block, FIXTURE.actor, FIXTURE.reason, 60)
        receipt = submit_preview(p, ticket.approval_id)
        note = receipt["payload"]["note"]
        body = s.outer.drafts[block].text.encode()
        expected = next(
            x["text"] for x in material["responses"] if x["target"] == block
        )
        if (
            receipt["dry_run"] is not True
            or receipt["pdf_hash"] is not None
            or receipt["content_hash"] != "sha256:" + hashlib.sha256(body).hexdigest()
            or expected.encode() != body
            or note["content"]["rebuttal"]["value"] != expected
            or note["forum"] != DEMO_FORUM
            or note["replyto"] != "fixture-" + block
        ):
            raise fail(root, "Submission preflight differs from the reviewed preview")
        (out / f"{block}-final.md").write_bytes(body)
        save(out / f"{block}-dry-run.json", receipt)
    final = flow.ctrl.view()
    if any(
        t.used or t.published_note_id or t.status != "ready"
        for t in final.approvals.items.values()
    ):
        raise fail(root, "A fixture approval was unexpectedly consumed")
    report = {
        "project": str(root),
        "adapter": p.validate_config().agents.default_adapter,
        "deliverables": str(out),
        "issues": len(s.issues.items),
        "tasks": len(s.tasks.items),
        "runs": len(s.runs.items),
        "evidence": list(s.research.evidence),
        "claims": list(s.research.claims),
        "critiques": len(s.outer.critiques),
        "dry_runs": len(blocks),
        "posted": sum(
            bool(t.published_note_id) for t in final.approvals.items.values()
        ),
        "approvals_used": sum(t.used for t in final.approvals.items.values()),
        "pdf_builds": len(s.research.builds),
    }
    save(out / "verification.json", report)
    return report
