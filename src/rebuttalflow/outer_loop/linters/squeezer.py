import re
from typing import Any

from rebuttalflow.models.metric import MetricCard
from rebuttalflow.models.response import ResponseDraft
from rebuttalflow.outer_loop.drafting.render import TOKEN, render


def squeeze(
    d: ResponseDraft, candidate: str, metrics: dict[str, MetricCard], limit: int
) -> dict[str, Any]:
    text, _, n = render(candidate, metrics)
    missing = []
    for span in d.locked_spans:
        if span.text in candidate:
            continue
        if (
            TOKEN.search(span.text)
            or not (value := render(span.text, metrics)[0])
            or value not in text
        ):
            missing.append(span.text)
    unresolved = list(dict.fromkeys(match[0] for match in TOKEN.finditer(text)))
    hints = [
        m[0]
        for m in re.finditer(
            r"we (?:would like to |sincerely )?thank (?:the )?reviewer[^.!?\n]*",
            text,
            re.IGNORECASE,
        )
    ]
    return {
        "current_chars": n,
        "limit": limit,
        "delta": max(n - limit, 0),
        "missing_locked_spans": missing,
        "unresolved_bindings": unresolved,
        "removable_filler_hints": hints,
        "passed": n <= limit and not missing and not unresolved,
    }
