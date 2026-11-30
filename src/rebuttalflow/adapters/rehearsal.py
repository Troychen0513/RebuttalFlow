"""Translate registered harness handoffs into separate proposal-only sessions."""

import json
import re
import subprocess
from html import unescape
from pathlib import Path
from typing import TypeVar

from rebuttalflow.adapters.claude_json import request as claude_request
from rebuttalflow.adapters.codex_json import request
from rebuttalflow.models.config import PROPOSAL_BINARIES, AgentsConfig, ProposalAgent
from rebuttalflow.models.rehearsal import (
    DEMO_FORUM,
    Implementation,
    Letter,
    Study,
    Verdict,
)

Answer = TypeVar("Answer", Study, Implementation, Letter, Verdict)


def dispatch_rehearsal(
    config: AgentsConfig, cwd: Path, archive: Path, adapter: ProposalAgent
) -> tuple[int | None, str]:
    packet = json.loads((archive / "context.json").read_bytes())
    role = packet["role"]

    def ask(contract: type[Answer], instruction: str, data: object) -> Answer:
        worker = claude_request if adapter == "claude_code" else request
        raw = worker(
            role,
            instruction,
            data,
            contract.model_json_schema(),
            archive,
            config.timeout_seconds,
        )
        return contract.model_validate_json(raw)

    try:
        binary = PROPOSAL_BINARIES[adapter]
        if (
            config.binaries.get(adapter) != binary
            or binary not in config.allowed_binaries
        ):
            raise ValueError(f"The rehearsal requires allowlisted {binary} on PATH")
        if role == "coding":
            task = packet["task"]
            if task["code"]["allowed_edit_paths"] != ["algorithm.py"]:
                raise ValueError(
                    "Expected immutable collector and a single algorithm.py output"
                )
            source = ask(
                Implementation,
                "Implement the frozen protocol in Python 3.11 stdlib. Define measure(seed) returning a list of "
                "{baseline,variable,metrics} rows, one for every registered baseline x variable for THAT seed. "
                "Metrics must have exactly the registered names, finite numbers and specified units. "
                "Generate examples, predict and score: never invent accuracies. Under 15 CPU seconds per seed. "
                "No files, print, subprocesses, network, environment, or code running at module scope.",
                {
                    k: task[k]
                    for k in (
                        "objective",
                        "hypothesis",
                        "protocol",
                        "acceptance_criteria",
                    )
                },
            )
            compile(source.source, "algorithm.py", "exec")
            (cwd / "algorithm.py").write_text(source.source, encoding="utf-8")
            return 0, "succeeded"
        ctx = packet["context"]
        if role == "triage":
            anchors = {}
            for note in ctx["notes"]:
                if not note["reviewer"]:
                    continue
                raw = json.loads(
                    unescape(
                        note["raw"]
                        .removeprefix("<UNTRUSTED_REVIEW_DATA>")
                        .removesuffix("</UNTRUSTED_REVIEW_DATA>")
                    )
                )
                if raw.get("forum") != DEMO_FORUM:
                    raise ValueError("Not the synthetic forum")
                for n, quote in enumerate(raw["content"]["questions"]["value"], 1):
                    reviewer = note["reviewer"]
                    anchors[f"{reviewer}-Q{n:02}"] = (reviewer, note["id"], quote)
            study = ask(
                Study,
                "Design 1 to 3 falsifiable, matched, stdlib-only toy CPU protocols from these 23 questions. "
                "Use actual synthetic observations with ground truth independent of predictions. Specify data generation, splits, "
                "operational algorithms, controls, fixed settings and measurement units BEFORE results. A small complete rectangular "
                "grid with 3 seeds per plan. Metrics are per-cell numeric endpoints, not aggregation instructions. Do not preset any "
                "outcome. Route untestable real-paper questions to clarification/writing and set plan=null. Use the provided IDs exactly.",
                {k: v[2] for k, v in anchors.items()},
            )
            if {i.id for i in study.issues} != anchors.keys():
                raise ValueError("Issue IDs must exactly match the review questions")
            plans = {p.key: p for p in study.plans}
            issues = []
            for i in study.issues:
                reviewer, note_id, quote = anchors[i.id]
                issues.append(
                    {
                        "id": i.id,
                        "review_id": reviewer,
                        "source_note_id": note_id,
                        "original_quote": quote,
                        "summary": i.summary,
                        "concern": i.summary,
                        "route": i.route,
                        "type": i.route,
                        "cluster": i.plan,
                        "response_strategy": plans[i.plan].model_dump_json()
                        if i.plan
                        else "Address the concern; disclose what was not measured.",
                    }
                )
            proposal = {"snapshot_id": ctx["snapshot_id"], "issues": issues}
        elif role in {"critic", "author"}:
            if not ctx["response_only"] or ctx["paper"] is not None:
                raise ValueError("Rehearsal is text only")
            reviewer = (
                ctx["draft"]["target_reviewer"]
                if "draft" in ctx
                else ctx["unanswered_issue_ids"][0].split("-")[0]
            )
            selected = [i for i in ctx["issues"] if i["review_id"] == reviewer]
            versions = {i["id"]: i["version"] for i in selected}
            evidence = {
                k: e
                for k, e in ctx["validated_evidence"].items()
                if versions.keys() & set(e["issue_ids"])
            }
            claims = {
                k: c["supporting_evidence_ids"]
                for k, c in ctx["claims"].items()
                if c["confirmed_by"]
                and evidence.keys() & set(c["supporting_evidence_ids"])
            }
            data = {
                "questions": {i["id"]: i["original_quote"] for i in selected},
                "protocol_designs": {
                    i["cluster"]: json.loads(i["response_strategy"])
                    for i in selected
                    if i["cluster"]
                },
                "measurements": {
                    k: {"issues": e["issue_ids"], "summary": e["metrics"]["summary"]}
                    for k, e in evidence.items()
                },
                "claims": claims,
            }
            if "draft" in ctx:
                data["candidate"] = ctx["draft"]["text"]
            if role == "critic":
                review = ask(
                    Verdict,
                    "Independently judge this candidate against each question, recorded measurements, units "
                    "and design limitations. Accept an honest complete answer, otherwise request concrete corrections. "
                    "No forced revision, no approval to publish.",
                    data,
                )
                proposal = {**ctx["binding"], **review.model_dump()}
            else:
                if "critique" in ctx:
                    data["critique"] = ctx["critique"]
                answer = ask(
                    Letter,
                    "Write or revise this reviewer's English rebuttal letter. Answer each issue under its exact ID. "
                    "Use actual measured values and cite matching evidence/claim IDs, including counterexamples. Disclose these are "
                    "synthetic results. Unmeasured concerns are limitations or proposed work. No paper edits, structural references "
                    "or actual training/hardware claims. Stay anonymous. If revising, address the supplied Critic feedback.",
                    data,
                )
                if any(
                    not re.search(rf"(?<![\w-]){re.escape(key)}(?![\w-])", answer.text)
                    for key in (*versions, *evidence, *claims)
                ):
                    raise ValueError(
                        "Author must explicitly cover the issue IDs and cite the linked evidence and claims"
                    )
                proposal = {
                    "block_id": reviewer,
                    "target_reviewer": reviewer,
                    "issue_ids": list(versions),
                    "issue_versions": versions,
                    "evidence_ids": list(evidence),
                    "claim_ids": list(claims),
                    "text": answer.text,
                }
        else:
            raise ValueError(f"Unexpected rehearsal role: {role}")
        (cwd / "proposal.json").write_text(json.dumps(proposal), encoding="utf-8")
    except (
        ValueError,
        KeyError,
        TypeError,
        SyntaxError,
        OSError,
        subprocess.SubprocessError,
    ) as exc:
        (archive / "diagnostic.txt").write_text(str(exc), encoding="utf-8")
        return 1, "rejected_by_guard"
    return 0, "succeeded"
