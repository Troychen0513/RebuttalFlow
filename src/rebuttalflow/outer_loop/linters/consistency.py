import re
from collections import defaultdict
from decimal import Decimal

from rebuttalflow.controller.project import Projection


def conflicts(s: Projection) -> list[tuple[str, str]]:
    values: dict[tuple[str, str], dict[str, set[Decimal]]] = defaultdict(
        lambda: defaultdict(set)
    )
    for k, d in s.drafts.items():
        groups = {s.issues[i].overlap_group for i in d.issue_ids if i in s.issues} - {
            None
        }
        for name, n, unit in re.findall(
            r"\b([A-Za-z][\w.-]*)\s*(?:=|:|\bis\b|\bwas\b)\s*([+-]?\d+(?:\.\d+)?)\s*(%?)",
            d.rendered_text,
            re.IGNORECASE,
        ):
            # Explicit metric labels must also agree between independent groups.
            for g in (groups or {"global"}) | {"workspace"}:
                values[str(g), name.lower() + unit][k].add(Decimal(n))
    return [
        (target, f"{label} conflicts across {', '.join(sorted(by_target))} ({group})")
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
