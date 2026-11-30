"""Proposal workers receive only aliased review prose and derived proposal data."""

import json
import re
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from rebuttalflow.adapters.claude_json import request as claude_request
from rebuttalflow.adapters.codex_json import request
from rebuttalflow.models.author_review import Reply, ReviewPlan
from rebuttalflow.models.config import ProposalAgent
from rebuttalflow.models.rehearsal import Verdict

DISCLOSURE = "These proposed experiments have not been run."


def dispatch(
    role: str,
    ctx: dict[str, Any],
    cwd: Path,
    archive: Path,
    timeout: float,
    adapter: ProposalAgent,
) -> tuple[int, str]:
    def ask(instruction: str, data: object, schema: dict[str, Any]) -> str:
        worker = claude_request if adapter == "claude_code" else request
        return worker(
            role, instruction, data, schema, archive, timeout, fictional=False
        )

    try:
        notes = {n["alias"]: n for n in ctx["official"]}
        result: dict[str, Any]
        if role == "triage":
            plan = ReviewPlan.model_validate_json(
                ask(
                    "Identify all actionable concerns, using an exact contiguous quote from one supplied field for each. Cover every reviewer. "
                    "Design feasible falsifiable experiments with matched controls, inputs, metrics and decision criteria. "
                    "Distinguish clarification from measurement. No paper, results, or execution budget have been supplied.",
                    {a: n["fields"] for a, n in notes.items()},
                    ReviewPlan.model_json_schema(),
                )
            )
            if {c.reviewer for c in plan.concerns} != notes.keys():
                raise ValueError("Planner must cover exactly the supplied reviewers")
            counts: Counter[str] = Counter()
            issues = []
            for c in plan.concerns:
                n = notes[c.reviewer]
                if not any(
                    c.quote in text
                    for values in n["fields"].values()
                    for text in values
                ):
                    raise ValueError(
                        "Planner quote is not in this reviewer's selected narrative"
                    )
                counts[c.reviewer] += 1
                strategy = c.response_strategy
                if c.experiment:
                    strategy += (
                        "\nProposed experiment (not run): "
                        + c.experiment.model_dump_json()
                    )
                issues.append(
                    {
                        "id": f"{c.reviewer}-Q{counts[c.reviewer]:02}",
                        "review_id": n["target"],
                        "source_note_id": n["id"],
                        "original_quote": c.quote,
                        "summary": c.summary,
                        "concern": c.summary,
                        "type": c.route,
                        "route": c.route,
                        "response_strategy": strategy,
                    }
                )
            result = {"snapshot_id": ctx["snapshot_id"], "issues": issues}
        else:
            draft = ctx.get("draft")
            first = draft["issue_ids"][0] if draft else ctx["unanswered_issue_ids"][0]
            alias = first.split("-")[0]
            n = notes[alias]
            selected = [i for i in ctx["issues"] if i["source_note_id"] == n["id"]]
            versions = {i["id"]: i["version"] for i in selected}
            empirical = any(i["route"] == "empirical" for i in selected)
            data = {
                "review": n["fields"],
                "issues": {
                    i["id"]: {"concern": i["summary"], "plan": i["response_strategy"]}
                    for i in selected
                },
                "character_limit": ctx["character_limit"],
            }
            if draft:
                data["candidate"] = draft["text"]
            if role == "critic":
                verdict = Verdict.model_validate_json(
                    ask(
                        "Independently check the candidate against the entire review, not just the issue list. Demand revision for omissions, unsupported paper facts or measured results, invented edits, identifying details or unrealistic promises. Accept a complete answer that distinguishes plans from results. Do not approve publication.",
                        data,
                        Verdict.model_json_schema(),
                    )
                )
                result = {**ctx["binding"], **verdict.model_dump()}
            elif role == "author":
                if "critique" in ctx:
                    data["feedback"] = {
                        k: ctx["critique"][k]
                        for k in ("coverage", "evidence", "tone_and_limits", "feedback")
                    }
                answer = Reply.model_validate_json(
                    ask(
                        "Draft or revise an anonymous English response to this reviewer. Address every issue under its literal issue ID. "
                        "No manuscript or measurements supplied: do not invent paper facts, numbers, completed edits, citations or results. "
                        "Describe experiments as proposals only. Do not refer to numbered manuscript sections or tables. "
                        "Respect the character limit if provided. For empirical concerns include this exact sentence: "
                        + DISCLOSURE,
                        data,
                        Reply.model_json_schema(),
                    )
                )
                if any(
                    not re.search(rf"(?<![\w-]){re.escape(i)}(?![\w-])", answer.text)
                    for i in versions
                ) or (empirical and DISCLOSURE not in answer.text):
                    raise ValueError(
                        "Reply lacks an issue ID or the required no-results disclosure"
                    )
                result = {
                    "block_id": alias,
                    "target_reviewer": n["target"],
                    "issue_ids": list(versions),
                    "issue_versions": versions,
                    "text": answer.text,
                    "no_evidence_reason": DISCLOSURE if empirical else None,
                }
            else:
                raise ValueError("Only planner, author and critic sessions are allowed")
        (cwd / "proposal.json").write_text(json.dumps(result), encoding="utf-8")
    except (
        KeyError,
        IndexError,
        ValueError,
        TypeError,
        OSError,
        subprocess.SubprocessError,
    ) as exc:
        (archive / "diagnostic.txt").write_text(str(exc), encoding="utf-8")
        return 1, "rejected_by_guard"
    return 0, "succeeded"
