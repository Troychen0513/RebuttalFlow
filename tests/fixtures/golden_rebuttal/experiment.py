"""Deterministic three-seed offline experiment; a negative outcome is intentional."""

import json
import os
import random
from pathlib import Path

rows = []
for seed in (7, 11, 17):
    sample = [random.Random(seed).uniform(-1, 1)]
    rows.append(
        {
            "baseline": "reference",
            "variable": "toy_scaling",
            "seed": seed,
            "precision": "fp64",
            "fixed_variables": ["batch=1"],
            "protocol_deviation": None,
            "metrics": {"gain": sum(sample) / len(sample)},
        }
    )
Path(os.environ["REBUTTAL_METRICS_PATH"]).write_text(json.dumps({"observations": rows}))
