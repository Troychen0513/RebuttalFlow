"""Offline external worker. Reads dispatch context; only writes a local proposal or entrypoint."""

import json
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent

# Each editorial challenge names a comparison the first author draft omits.
# The critic checks its measurements in the actual text, not the version number.
CHALLENGES = {
    "R1-Q01": (
        ("bucket", "continuous"),
        ("bucket/unordered", "continuous/unordered"),
        "Report the unordered control too; the favorable ordered slice alone cannot answer the question.",
    ),
    "R2-Q02": (
        ("frozen-adapter", "augmented-tuning"),
        ("frozen_adapter/composition", "augmented_ft/composition"),
        "Show the two alternative tuning controls for composition; a comparison with ordinary tuning alone is incomplete.",
    ),
    "R3-Q02": (
        ("structured", "matched tuning"),
        ("structured/unseen", "matched_ft/unseen"),
        "Separate unseen from merely rare pairs and give both arms before discussing generalization.",
    ),
}


def measurements(evidence, metric):
    return {
        f"{c['baseline']}/{c['variable']}": c["mean"]
        for c in evidence["metrics"]["summary"]
        if c["metric"] == metric
    }


def triage(ctx, reviews, designs):
    issues = []
    for reviewer, comments in reviews.items():
        note = next(n for n, r in ctx["reviewers"].items() if r == reviewer)
        for n, comment in enumerate(comments, 1):
            plan = comment.get("plan")
            route = "empirical" if plan else comment["route"]
            issues.append(
                {
                    "id": f"{reviewer}-Q{n:02}",
                    "review_id": reviewer,
                    "source_note_id": note,
                    "original_quote": comment["quote"],
                    "summary": comment["quote"],
                    "concern": comment["quote"],
                    "type": route,
                    "route": route,
                    "cluster": plan,
                    "response_strategy": designs[plan]["question"]
                    if plan
                    else comment["answer"],
                }
            )
    return {"snapshot_id": ctx["snapshot_id"], "issues": issues}


def support(ctx, issue_id):
    [(eid, e)] = [
        (k, e)
        for k, e in ctx["validated_evidence"].items()
        if issue_id in e["issue_ids"]
    ]
    [cid] = [
        k
        for k, c in ctx["claims"].items()
        if c["confirmed_by"] and eid in c["supporting_evidence_ids"]
    ]
    if not e["human_verified"]:
        raise ValueError(f"Unverified {eid}")
    return eid, e, cid


def critic(ctx, designs):
    draft = ctx["draft"]
    body = draft["text"]
    checks = {}
    for issue in ctx["issues"]:
        if issue["review_id"] != draft["target_reviewer"]:
            continue
        key = issue["id"]
        heading = f"**{key}. {issue['summary']}**\n\n"
        answer = body.partition(heading)[2].split("\n\n**", 1)[0]
        if not answer.strip() or key not in draft["issue_ids"]:
            checks["coverage"] = f"Answer the question anchored at {key}."
        if issue["cluster"]:
            eid, e, cid = support(ctx, key)
            if f"[{eid}, {cid}]" not in answer:
                checks["citations"] = f"Cite {eid} and {cid} alongside {key}."
            if key in CHALLENGES:
                arms, cells, request = CHALLENGES[key]
                observed = measurements(e, designs[issue["cluster"]]["metric"])
                expected = [f"{observed[cell]:.1f}" for cell in cells]
                condition = cells[0].split("/")[1]
                if not any(
                    condition in sentence
                    and 0 <= sentence.find(arms[0]) < sentence.find(arms[1])
                    and re.findall(r"(-?\d+(?:\.\d+)?)%", sentence) == expected
                    for sentence in re.split(r"(?<=[.!?])\s+", answer.lower())
                ):
                    checks["control"] = request
    if "not paper results" not in body or "No manuscript changes" not in body:
        checks["limits"] = "Disclose the simulation and manuscript boundaries."
    return {
        **ctx["binding"],
        "verdict": "revise" if checks else "accept",
        "coverage": checks.get("coverage", "Each anchored question has an answer."),
        "evidence": checks.get("control")
        or checks.get("citations")
        or "Control measurements and citations match the evidence.",
        "tone_and_limits": checks.get(
            "limits", "Simulation and manuscript boundaries explicit."
        ),
        "feedback": " ".join(checks.values())
        or "The requested comparison is supported and scoped to this simulation.",
    }


def author(ctx, reviews, designs):
    reviewer = (
        ctx["draft"]["target_reviewer"]
        if "draft" in ctx
        else ctx["unanswered_issue_ids"][0].split("-")[0]
    )
    issues = sorted(
        (i for i in ctx["issues"] if i["review_id"] == reviewer), key=lambda i: i["id"]
    )
    evidence_ids, claim_ids, paragraphs = set(), set(), []
    for issue, comment in zip(issues, reviews[reviewer], strict=True):
        key = issue["cluster"]
        answer = comment.get("answer")
        if key:
            eid, e, cid = support(ctx, issue["id"])
            evidence_ids.add(eid)
            claim_ids.add(cid)
            observed = measurements(e, designs[key]["metric"])
            answer = (answer or designs[key]["finding"]).format_map(observed)
            if "critique" in ctx and "revision" in comment:
                if (
                    ctx["critique"]["verdict"] != "revise"
                    or CHALLENGES[issue["id"]][2] not in ctx["critique"]["feedback"]
                ):
                    raise ValueError("Unexpected editorial request")
                answer += " " + comment["revision"].format_map(observed)
            answer += f" [{eid}, {cid}]"
        paragraphs.append(f"**{issue['id']}. {comment['quote']}**\n\n{answer}")
    intro = (
        f"Thank you, Reviewer {reviewer[1:]}. These are simulated observations, not paper results. "
        "We used the same 256 draws per condition within each of three seeds. No manuscript changes were made."
    )
    return {
        "block_id": reviewer,
        "target_reviewer": reviewer,
        "issue_ids": [i["id"] for i in issues],
        "issue_versions": {i["id"]: i["version"] for i in issues},
        "evidence_ids": sorted(evidence_ids),
        "claim_ids": sorted(claim_ids),
        "text": "\n\n".join([intro, *paragraphs]),
    }


def main():
    packet = json.loads(Path(sys.argv[1]).read_text())
    designs = yaml.safe_load((HERE / "designs.yaml").read_text())
    role = packet["role"]
    if role == "coding":
        entry = packet["task"]["code"]["entrypoint"]
        plan = Path(entry).stem
        if plan not in designs or entry != plan + ".py":
            raise ValueError(f"Unknown experiment entrypoint: {entry}")
        Path(entry).write_text(f"from experiment import run\nrun({plan!r})\n")
        return
    reviews = yaml.safe_load((HERE / "reviews.yaml").read_text())
    if role == "triage":
        proposal = triage(packet["context"], reviews, designs)
    elif role in {"author", "critic"}:
        ctx = packet["context"]
        if not ctx["response_only"] or ctx["paper"] is not None:
            raise ValueError("This fixture only handles a reply without a manuscript")
        proposal = (
            critic(ctx, designs) if role == "critic" else author(ctx, reviews, designs)
        )
    else:
        raise ValueError(role)
    Path("proposal.json").write_text(json.dumps(proposal))


if __name__ == "__main__":
    main()
