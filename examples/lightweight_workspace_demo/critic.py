#!/usr/bin/env python3
"""Offline fixture critic, not an independent scientific assessment."""

import json
import sys
from pathlib import Path

ctx = json.loads(Path(sys.argv[1]).read_text())["context"]
text = ctx["draft"]["text"]
assert (
    ctx["draft"]["target_reviewer"] == "R1" and "ordered" in text and "shuffled" in text
)
Path("proposal.json").write_text(
    json.dumps(
        {
            **ctx["binding"],
            "verdict": "accept",
            "coverage": "Both fictional R1 questions have a mapped reply.",
            "evidence": "Verified fixture wording only.",
            "tone_and_limits": "The unmeasured condition is explicit.",
            "feedback": "No fixture revision requested.",
        }
    )
)
