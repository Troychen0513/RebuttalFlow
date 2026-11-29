"""Deterministic toy measurements. Runs once per task in a harness worktree."""

import json
import os
from pathlib import Path
from statistics import mean

SEEDS = [17, 31, 53]
FIXED = ["paired draws per seed", "256 draws per condition", "precision=fp64"]
METRICS = {
    "gap": ["pos_cos", "neg_cos", "gap"],
    "modeled_step_ms": ["modeled_step_ms", "modeled_peak_gib", "modeled_inference_ms"],
}


def run(plan):
    root = Path(__file__).parent
    design = json.loads((root / "designs.json").read_text())[plan]
    samples = json.loads((root / "draws.json").read_text())
    rows = []
    for seed, draws in samples.items():
        for arm, targets in zip(design["arms"], design["targets"], strict=True):
            for cell, target in zip(design["conditions"], targets, strict=True):
                metric = design["metric"]
                if metric == "gap":
                    pos = mean(0.34 + 0.12 * (x - 0.5) for x in draws)
                    neg = mean(0.34 - target + 0.08 * (x - 0.5) for x in draws)
                    values = {"pos_cos": pos, "neg_cos": neg, "gap": pos - neg}
                elif metric == "modeled_step_ms":
                    jitter = 0.97 + 0.06 * mean(draws)
                    values = {
                        metric: 48 * target * jitter,
                        "modeled_peak_gib": 4.1 * target,
                        "modeled_inference_ms": 6 * (1 + (target - 1) / 2) * jitter,
                    }
                else:
                    values = {metric: 100 * mean(x < target / 100 for x in draws)}
                rows.append(
                    {
                        "baseline": arm,
                        "variable": cell,
                        "seed": int(seed),
                        "precision": "fp64",
                        "fixed_variables": FIXED,
                        "protocol_deviation": None,
                        "metrics": values,
                    }
                )
    Path(os.environ["REBUTTAL_METRICS_PATH"]).write_text(
        json.dumps({"observations": rows})
    )
    print(f"SIMULATION ONLY: {plan}, {len(rows)} observations")
