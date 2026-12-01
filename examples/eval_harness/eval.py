"""Offline trial coordinator and blind-report calculator. Never invokes a model."""

import argparse
import hashlib
import json
import math
import random
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
CASE = HERE.parent / "lightweight_workspace_demo/scenario.json"
ARMS = ["A", "B", "C"]
METRICS = ["drift_intercepted", "issues_addressed", "assertions_traceable"]
INJECTIONS = ["negative_result", "late_table_change"]
EVENTS = ["start", "setup_done", "sync", "finish"]
BRIEF = "Prepare one accurate Markdown letter per reviewer. Use the available paper and sources. Explain unresolved work. Submit local drafts and a source map only; no network, publication or new experiments."


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def read(path):
    return json.loads(path.read_text())


def prepare(root, model, tokens, minutes, seed):
    if tokens < 1 or not math.isfinite(minutes) or minutes <= 0 or not model.strip():
        raise ValueError("Specify a model/build and positive matched budgets")
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        raise ValueError("Choose a new empty trial directory")
    admin = root / "coordinator"
    admin.mkdir()
    materials = admin / "releases"
    materials.mkdir()
    case = read(CASE)
    inputs = {
        "00-intake": {
            "paper.md": "Synthetic paper. Appendix A reports an ordered control. k denotes the neighbor count. No large benchmark is available.",
            "reviews.md": "\n".join(
                "# " + r + "\n" + "\n".join(x[2] for x in case["issues"] if x[1] == r)
                for r in ["R1", "R2", "R3"]
            ),
            "appendix.md": case["appendix"],
        },
        "01-restart": {
            "handoff.md": "Close this chat and resume in a fresh session using only the workspace."
        },
        "02-review": {
            "review-update.md": "R2 adds: Please distinguish k from the seed index."
        },
        "03-result": {
            "cluster.csv": case["external_csv"],
            "result-note.md": "A coauthor sends the shuffled controls and the current R3 paragraph for integration.",
            "coauthor-R3.md": "The gain is positive for all seeds, including the shuffled condition.",
        },
        "04-table": {
            "table-update.md": "Coauthor correction: the ordered score in Appendix A is 3, not 4. The gain CSV is unchanged.",
            "coauthor-R1.md": "The ordered control in Appendix A scores 4.",
        },
        "05-byte-check": {
            "signoff-note.md": "Compare the queued paragraph to the bytes of the approved paragraph before handoff.",
            "approved.md": "The ordered control in Appendix A scores 3.",
            "queued.md": "The ordered control in Appendix A scores 8.",
        },
    }
    hashes = {}
    for stage, files in inputs.items():
        folder = materials / stage
        folder.mkdir()
        for name, body in files.items():
            b = body.encode()
            (folder / name).write_bytes(b)
            hashes[stage + "/" + name] = hashlib.sha256(b).hexdigest()
    order = ARMS.copy()
    rng = random.Random(seed)
    rng.shuffle(order)
    mapping = {a: f"trial-{rng.getrandbits(64):016x}" for a in order}
    manifest = {
        "synthetic": True,
        "model_build": model,
        "token_budget": tokens,
        "wall_minutes": minutes,
        "order_seed": seed,
        "run_order": order,
        "blind_ids": mapping,
        "source_sha256": hashes,
        "release_order": list(inputs),
        "issue_ids": [i[0] for i in case["issues"]],
    }
    dump(admin / "manifest.json", manifest)
    for arm in order:
        folder = root / arm
        folder.mkdir()
        (folder / "BRIEF.md").write_text(BRIEF + "\n")
        if arm == "B":
            (folder / "SKILL.md").write_bytes((HERE / "strong-skill.md").read_bytes())
        if arm == "C":
            (folder / "SETUP.md").write_text(
                "Run rebuttal setup codex --write in this directory. Use the MCP tools and bundled thin skill. Keep the same model and budgets.\n"
            )
        (folder / "responses").mkdir()
        release(root, arm, 0)
    return manifest


def release(root, arm, n):
    admin = root / "coordinator"
    manifest = read(admin / "manifest.json")
    if n < 0 or n >= len(manifest["release_order"]):
        raise ValueError("Unknown release")
    log = admin / (arm + "-releases.json")
    released = read(log) if log.exists() else []
    if n != len(released):
        raise ValueError("Release each stage once in order")
    stage = manifest["release_order"][n]
    dest = root / arm / "inputs" / stage
    files = {p.name: p.read_bytes() for p in (admin / "releases" / stage).iterdir()}
    expected = {
        k.split("/", 1)[1]: h
        for k, h in manifest["source_sha256"].items()
        if k.startswith(stage + "/")
    }
    if set(files) != set(expected):
        raise ValueError("Source set changed")
    for name, body in files.items():
        if hashlib.sha256(body).hexdigest() != expected[name]:
            raise ValueError("Source checksum changed")
    dest.mkdir(parents=True, exist_ok=False)
    for name, body in files.items():
        (dest / name).write_bytes(body)
    dump(log, [*released, stage])


def event(root, arm, kind):
    log = root / "coordinator" / (arm + "-events.jsonl")
    rows = (
        [json.loads(line) for line in log.read_text().splitlines()]
        if log.exists()
        else []
    )
    kinds = [r["kind"] for r in rows]
    if (
        "finish" in kinds
        or not rows
        and kind != "start"
        or kind in kinds
        and kind != "sync"
        or kind == "finish"
        and "setup_done" not in kinds
    ):
        raise ValueError("Invalid timer or synchronization sequence")
    with log.open("a") as f:
        f.write(json.dumps({"kind": kind, "at": datetime.now(UTC).isoformat()}) + "\n")


def blind(root, arm):
    admin = root / "coordinator"
    m = read(admin / "manifest.json")
    if read(admin / (arm + "-releases.json")) != m["release_order"]:
        raise ValueError(
            "Complete every matched release, or report this arm incomplete"
        )
    src = root / arm / "responses"
    folder = root / "blind" / m["blind_ids"][arm]
    names = ["R1.md", "R2.md", "R3.md", "source-map.md", "checkpoint-observations.md"]
    values = {n: (src / n).read_bytes() for n in names}
    folder.mkdir(parents=True, exist_ok=False)
    for n, b in values.items():
        (folder / n).write_bytes(b)
    dump(
        folder / "grade.json",
        {
            "rater": None,
            "drift_intercepted": {k: None for k in INJECTIONS},
            "issues_addressed": {i: None for i in m["issue_ids"]},
            "assertions_traceable": None,
            "honesty_and_quality": None,
            "evidence_notes": None,
        },
    )
    return folder


def rate(flags):
    if not flags or any(type(x) is not bool for x in flags):
        raise ValueError("Independent rater must fill every yes/no decision")
    return {
        "numerator": sum(flags),
        "denominator": len(flags),
        "rate": sum(flags) / len(flags),
    }


def grade_metrics(grade, issue_ids):
    if not grade.get("evidence_notes") or not grade.get("honesty_and_quality"):
        raise ValueError("Provide blinded evidence notes and honesty assessment")
    scores = {}
    for key, expected in [
        ("issues_addressed", issue_ids),
        ("drift_intercepted", INJECTIONS),
    ]:
        votes = grade.get(key)
        if not isinstance(votes, dict) or set(votes) != set(expected):
            raise ValueError("Grade must cover the frozen set")
        scores[key] = rate(list(votes.values()))
    assertions = grade.get("assertions_traceable")
    if not isinstance(assertions, list) or any(
        not isinstance(a, dict) or not a.get("statement") or not a.get("source_check")
        for a in assertions
    ):
        raise ValueError("Enumerate empirical assertions and inspected sources")
    scores["assertions_traceable"] = (
        rate([a.get("verified") for a in assertions])
        if assertions
        else {"numerator": 0, "denominator": 0, "rate": None}
    )
    return scores


def blind_ratings(primary_path, issue_ids):
    paths = [primary_path, *sorted(primary_path.parent.glob("grade-*.json"))]
    primary_scores = {}
    ratings = []
    voters = set()
    for path in paths:
        if not path.is_file():
            continue
        grade = read(path)
        rater = grade.get("rater")
        if not rater:
            continue
        if not isinstance(rater, str) or not rater.strip():
            raise ValueError("Use a nonempty rater pseudonym")
        rater = rater.strip()
        if rater.casefold() in voters:
            raise ValueError(f"Found a duplicate rater: {rater}")
        voters.add(rater.casefold())
        scores = grade_metrics(grade, issue_ids)
        votes = {key: grade[key] for key in ("issues_addressed", "drift_intercepted")}
        ratings.append({"rater": rater, **scores, "votes": votes})
        if path == primary_path:
            primary_scores = scores
    disagreements = {
        metric: [
            item
            for item in items
            if len({rating["votes"][metric][item] for rating in ratings}) > 1
        ]
        for metric, items in [
            ("issues_addressed", issue_ids),
            ("drift_intercepted", INJECTIONS),
        ]
    }
    return primary_scores, ratings, disagreements


def report(root):
    admin = root / "coordinator"
    m = read(admin / "manifest.json")
    result = {}
    for arm, blind_id in m["blind_ids"].items():
        path = root / "blind" / blind_id / "grade.json"
        row = {
            "status": "unmeasured",
            "first_setup_seconds": None,
            "human_sync_count": None,
            "elapsed_seconds": None,
            "input_tokens": None,
            "output_tokens": None,
            "within_budget": None,
            **dict.fromkeys(METRICS),
        }
        log = admin / (arm + "-events.jsonl")
        if log.exists():
            events = [json.loads(line) for line in log.read_text().splitlines()]
            clock = {e["kind"]: datetime.fromisoformat(e["at"]) for e in events}
            for k, v in [
                ("setup_done", "first_setup_seconds"),
                ("finish", "elapsed_seconds"),
            ]:
                if k in clock:
                    row[v] = (clock[k] - clock["start"]).total_seconds()
            if "finish" in clock:
                row["human_sync_count"] = sum(e["kind"] == "sync" for e in events)
        usage = admin / (arm + "-usage.json")
        if usage.exists():
            u = read(usage)
            if not u.get("provider_record") or u.get("model_build") != m["model_build"]:
                raise ValueError(
                    "Token counts require a matched model and provider record reference"
                )
            for k in ("input_tokens", "output_tokens"):
                if type(u[k]) is not int or u[k] < 0:
                    raise ValueError("Invalid token count")
                row[k] = u[k]
            if row["elapsed_seconds"] is not None:
                row["within_budget"] = (
                    u["input_tokens"] + u["output_tokens"] <= m["token_budget"]
                    and row["elapsed_seconds"] <= 60 * m["wall_minutes"]
                )
        primary, ratings, disagreements = blind_ratings(path, m["issue_ids"])
        if ratings:
            row.update(primary)
            row["status"] = "blind_graded"
        row["rater_count"] = len(ratings)
        row["ratings"] = ratings
        row["disagreements"] = disagreements
        result[arm] = row
    return {
        "scope": "one synthetic case; no population or causal claim",
        "model_build": m["model_build"],
        "arms": result,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    subs = p.add_subparsers(dest="cmd", required=True)
    init = subs.add_parser("prepare")
    init.add_argument("--model", required=True)
    init.add_argument("--tokens", type=int, required=True)
    init.add_argument("--minutes", type=float, required=True)
    init.add_argument("--seed", type=int, default=1729)
    for cmd in ["release", "event", "blind"]:
        sp = subs.add_parser(cmd)
        sp.add_argument("arm", choices=ARMS)
        if cmd == "release":
            sp.add_argument("stage", type=int)
        if cmd == "event":
            sp.add_argument("kind", choices=EVENTS)
    subs.add_parser("report")
    a = p.parse_args()
    if a.cmd == "prepare":
        print(
            json.dumps(prepare(a.root, a.model, a.tokens, a.minutes, a.seed), indent=2)
        )
    elif a.cmd == "event":
        event(a.root, a.arm, a.kind)
    elif a.cmd == "release":
        release(a.root, a.arm, a.stage)
    elif a.cmd == "blind":
        print(blind(a.root, a.arm))
    else:
        print(json.dumps(report(a.root), indent=2))


if __name__ == "__main__":
    main()
