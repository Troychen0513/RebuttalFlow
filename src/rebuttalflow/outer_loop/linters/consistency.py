import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from rebuttalflow.controller.project import Projection

NON_METRIC_LABELS = frozenset(
    [
        "it",
        "this",
        "that",
        "there",
        "these",
        "those",
        "k",
        "n",
        "seed",
        "seeds",
        "epoch",
        "epochs",
    ]
)


def conflicts(s: Projection) -> list[tuple[str, str]]:
    values: dict[tuple[str, str], dict[str, set[Decimal]]] = defaultdict(
        lambda: defaultdict(set)
    )
    for k, d in s.drafts.items():
        groups = {s.issues[i].overlap_group for i in d.issue_ids if i in s.issues} - {
            None
        }
        for name, n, unit in re.findall(
            r"\b([A-Za-z][\w.-]*)\s*(?:=|:|\bis\b|\bwas\b)\s*"
            r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)(?![\deE]|[.,]\d|\.[eE])\s*(%?)",
            d.rendered_text,
            re.IGNORECASE,
        ):
            if name.casefold() in NON_METRIC_LABELS:
                continue
            try:
                value = Decimal(n)
            except InvalidOperation:
                continue
            # Matching prose labels are hints, not evidence of a shared metric.
            for g in (groups or {"global"}) | {"workspace"}:
                values[str(g), name.lower() + unit][k].add(value)
    return [
        (
            target,
            f"Check {label} across {', '.join(sorted(by_target))} ({group}); values may refer to different conditions.",
        )
        for (group, label), by_target in values.items()
        if (
            group != "workspace"
            or not any(
                g != "workspace" and label == other and set(m) == set(by_target)
                for (g, other), m in values.items()
            )
        )
        and len(by_target) > 1
        and len({frozenset(v) for v in by_target.values()}) > 1
        for target in by_target
    ]
