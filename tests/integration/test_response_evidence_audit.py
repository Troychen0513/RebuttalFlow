import hashlib
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from rebuttalflow.cli.main import app


@pytest.fixture
def inputs(tmp_path):
    files = {
        "reviews": {
            "reviews": [
                {
                    "id": "R1",
                    "excerpt": "Compare both conditions.",
                    "source": "Review 1",
                },
            ]
        },
        "results": {
            "results": [
                {
                    "id": "E1",
                    "source": "Table 3",
                    "scope": "Fixed test protocol",
                    "metric": "Accuracy",
                    "unit": "%",
                    "conditions": {
                        "clean": {"ours": 83, "control": 76},
                        "shifted": {"ours": 70, "control": 79},
                    },
                }
            ]
        },
        "draft": {
            "text": "Ours is better in both conditions.",
            "claims": [
                {
                    "id": "C1",
                    "quote": "Ours is better in both conditions.",
                    "review_ids": ["R1"],
                    "checks": [
                        {
                            "result": "E1",
                            "method": "ours",
                            "op": ">",
                            "baseline": "control",
                        }
                    ],
                }
            ],
        },
    }
    return tmp_path, files


def run(root, inputs, *, markdown=False):
    args = ["--project-dir", str(root / "uninitialized"), "draft", "evidence-audit"]
    if not markdown:
        args.insert(0, "--json")
    for name, data in inputs.items():
        path = root / (name + ".yaml")
        path.write_text(data if isinstance(data, str) else json.dumps(data))
        args.extend(("--" + name, str(path)))
    return CliRunner().invoke(app, args)


def test_broad_claim_reports_counterexample_and_binds_inputs(inputs):
    root, files = inputs
    outcome = run(root, files)
    report = json.loads(outcome.stdout)
    assert outcome.exit_code == 4 and not report["passed"]
    [claim] = report["claims"]
    assert claim["verdict"] == "contradicted"
    assert [(row["condition"], row["verdict"]) for row in claim["checks"]] == [
        ("clean", "supported"),
        ("shifted", "contradicted"),
    ]
    assert claim["checks"][1]["observed"] == "70"
    assert claim["checks"][1]["reference"] == "79"
    assert claim["checks"][1]["source"] == "Table 3"
    assert (
        report["input_sha256"]["draft"]
        == hashlib.sha256((root / "draft.yaml").read_bytes()).hexdigest()
    )
    assert not (root / "uninitialized").exists()


def test_scoped_claim_passes_and_stdout_is_markdown(inputs):
    root, files = inputs
    quote = "Ours is better | in the <clean> condition."
    files["draft"]["text"] = files["draft"]["claims"][0]["quote"] = quote
    files["draft"]["claims"][0]["checks"][0]["condition"] = "clean"
    outcome = run(root, files, markdown=True)
    assert outcome.exit_code == 0, outcome.output
    assert "| Claim | Review" in outcome.stdout and "supported" in outcome.stdout
    assert r"better \| in the &lt;clean&gt;" in outcome.stdout


def test_missing_cell_is_not_skipped_and_unlinked_review_is_explicit(inputs):
    root, files = inputs
    del files["results"]["results"][0]["conditions"]["shifted"]["control"]
    files["reviews"]["reviews"].append({"id": "R2", "excerpt": "How fast?"})
    outcome = run(root, files)
    report = json.loads(outcome.stdout)
    assert outcome.exit_code == 4
    assert report["claims"][0]["verdict"] == "insufficient"
    assert report["reviews"][1]["claim_ids"] == []


def test_numeric_claim_keeps_source_precision(inputs):
    root, files = inputs
    files["draft"]["claims"][0]["checks"][0] = {
        "result": "E1",
        "condition": "clean",
        "method": "ours",
        "op": "==",
        "value": "0.3",
    }
    files["results"] = json.dumps(files["results"]).replace(
        '"ours": 83', '"ours": 0.30000000000000000001'
    )
    outcome = run(root, files)
    assert outcome.exit_code == 4, outcome.output
    [check] = json.loads(outcome.stdout)["claims"][0]["checks"]
    assert check["verdict"] == "contradicted"
    assert check["observed"] == "0.30000000000000000001"


def test_unannotated_evidence_does_not_pass(inputs):
    root, files = inputs
    files["draft"]["claims"][0]["checks"] = []
    outcome = run(root, files)
    assert outcome.exit_code == 4, outcome.output
    [claim] = json.loads(outcome.stdout)["claims"]
    assert claim["verdict"] == "insufficient" and claim["checks"] == []


@pytest.mark.parametrize(
    "bad_input", ["quote", "review", "duplicate-cell", "infinite", "both"]
)
def test_invalid_inputs_fail_before_reporting(inputs, bad_input):
    root, files = inputs
    claim = files["draft"]["claims"][0]
    match bad_input:
        case "quote":
            claim["quote"] = "Not in the submitted draft"
        case "review":
            claim["review_ids"] = ["unknown"]
        case "duplicate-cell":
            files["results"] = json.dumps(files["results"]).replace(
                '"ours": 83', '"ours": 83, "ours": 100'
            )
        case "infinite":
            files["results"]["results"][0]["conditions"]["clean"]["ours"] = "Infinity"
        case "both":
            claim["checks"][0]["value"] = 50
    outcome = run(root, files)
    assert outcome.exit_code == 2 and not outcome.stdout
    assert json.loads(outcome.stderr)["error"]
    assert not (root / "uninitialized").exists()


def test_public_case(tmp_path):
    example = Path(__file__).resolve().parents[2] / "examples" / "public_evidence_audit"
    argv = [
        "--project-dir",
        str(tmp_path / "no-workspace"),
        "--json",
        "draft",
        "evidence-audit",
    ]
    for name in ("reviews", "results", "draft"):
        argv.extend(("--" + name, str(example / (name + ".yaml"))))
    outcome = CliRunner().invoke(app, argv)
    assert outcome.exit_code == 4, outcome.output
    report = json.loads(outcome.stdout)
    snapshot = example.parents[1] / "website" / "src" / "data" / "audit-case.json"
    assert report == json.loads(snapshot.read_text(encoding="utf-8"))
    assert {row["id"]: row["verdict"] for row in report["claims"]} == {
        "C1": "supported",
        "C2": "contradicted",
        "C3": "insufficient",
    }
    [counterexample] = [
        check
        for check in report["claims"][1]["checks"]
        if check["verdict"] == "contradicted"
    ]
    assert (
        counterexample["condition"],
        counterexample["observed"],
        counterexample["reference"],
    ) == ("BSD68", "27.95", "28.20")
    argv.remove("--json")
    markdown = CliRunner().invoke(app, argv)
    assert markdown.exit_code == 4
    assert markdown.stdout == (example / "report.md").read_text(encoding="utf-8")
    assert not (tmp_path / "no-workspace").exists()
