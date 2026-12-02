"""Build the public Noise2Same review desk from two excerpts and published Table 3."""

import argparse
import csv
from pathlib import Path

import yaml

from rebuttalflow.controller.project import Project
from rebuttalflow.models.workspace import WorkspaceConfig
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.drafting.share_html import share
from rebuttalflow.outer_loop.ingestion.text import import_reviews

src = Path(__file__).resolve().parent


def build(root: Path) -> None:
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    p = Project(root)
    cfg = WorkspaceConfig(
        project_name="Noise2Same",
        venue="neurips",
        frozen_pdf_path="paper.pdf" if (root / "paper.pdf").is_file() else None,
    )
    p.init(cfg, import_reviews(src / "reviews.md"))
    t = WorkspaceTools(p)
    results = yaml.safe_load((src / "results.yaml").read_text())["results"][0][
        "conditions"
    ]
    with (root / "published-table-3.csv").open("x") as f:
        writer = csv.writer(f)
        writer.writerow(["Dataset", "Noise2Same", "Noise2Self-Donut"])
        writer.writerows(
            [k, v["Noise2Same"], v["Noise2Self-Donut"]] for k, v in results.items()
        )
    for reviewer, title, action in [
        ("R1", "Baseline comparison", "clarify"),
        ("R3", "Real-noise evaluation", "limitation"),
    ]:
        quote = t.get_context("reviewer", reviewer).raw_text.strip()
        t.upsert_issues(
            [
                {
                    "id": reviewer + "-Q1",
                    "reviewer_id": reviewer,
                    "summary": title,
                    "action_type": action,
                    "original_quote": quote,
                    "pdf_anchor": "p.8 Table 3",
                }
            ]
        )
    t.bind_metric(
        "T3",
        "published-table-3.csv",
        ["R1-Q1", "R3-Q1"],
        "Published Table 3 (PSNR, dB)",
    )
    t.save_draft(
        "R1",
        "## Matched entries, not a blanket claim\n\nOn ImageNet, Noise2Same reports **{{metric:T3.ImageNet_Noise2Same:.2f}} dB**, compared with {{metric:T3.ImageNet_Noise2Self-Donut:.2f}} dB for Noise2Self-Donut. On BSD68 the order reverses. These entries cannot establish that the baseline implementations were equally tuned.\n\n{{table:T3}}",
        ["R1-Q1"],
    )
    t.save_draft(
        "R3",
        "## The missing comparison\n\nThe transcribed table contains no SIDD result. We cannot use its ImageNet or BSD68 scores to answer the real-noise question.",
        ["R3-Q1"],
    )
    t.save_draft(
        "common",
        r"""## Noise2Same / Evidence audit

Illustrative replies, not the historical authors' rebuttal. Review excerpts are from the public NeurIPS 2020 proceedings; numbers below are transcribed from Xie et al., Table 3 (p. 8). No experiment was rerun.

The metric is peak signal-to-noise ratio: $\mathrm{PSNR}=10\log_{10}(R^2/\mathrm{MSE})$. Larger is better only within matched conditions.

{{table:T3}}""",
    )
    assert t.check_preflight()["passed"]
    share(p, root / "review-pack.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
