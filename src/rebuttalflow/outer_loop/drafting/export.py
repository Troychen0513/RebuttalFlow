from __future__ import annotations

import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Literal

from rebuttalflow.controller.project import Project
from rebuttalflow.outer_loop.linters import check

if TYPE_CHECKING:
    from rebuttalflow.controller.project import Projection

Format = Literal["openreview", "one-page-tex"]


def tex(text: str) -> str:
    special = {
        "\\": r"\textbackslash{}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return re.sub(r"[\\~^%&#_{}$]", lambda m: special.get(m[0], "\\" + m[0]), text)


def export_replies(p: Project, out: Path, fmt: Format) -> dict[str, int]:
    return _export_snapshot(p, out, fmt, p.read())


def _export_snapshot(
    p: Project, out: Path, fmt: Format, s: Projection
) -> dict[str, int]:
    report = check(p, state=s)
    if not report["passed"]:
        raise ValueError(
            "Preflight failed: " + json.dumps(report["findings"], ensure_ascii=False)
        )
    out = out.absolute()
    if out.resolve() != out or out.exists() or out.is_relative_to(p.workspace.root):
        raise ValueError("Choose a new export directory outside .rebuttal")
    counts = {k: d.char_count for k, d in s.drafts.items()}
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp) / "export"
        dest.mkdir()
        if fmt == "openreview":
            for key, d in s.drafts.items():
                (dest / (key + ".md")).write_text(d.rendered_text, encoding="utf-8")
        else:
            body = [
                r"\documentclass[10pt]{article}",
                r"\usepackage[margin=1in]{geometry}",
                r"\begin{document}",
            ]
            for k, d in s.drafts.items():
                body.append(r"\paragraph{" + tex(k) + "}")
                # Replace bound tables with tabular blocks, escaping all author data.
                remaining = d.rendered_text
                for line in remaining.split("\n\n"):
                    for m in s.metrics.values():
                        if m.markdown_table in line:
                            before, after = line.split(m.markdown_table, 1)
                            body.extend(
                                [
                                    tex(before),
                                    r"\begin{tabular}{" + ("l" * len(m.columns)) + "}",
                                    " & ".join(tex(c) for c in m.columns) + r" \\",
                                    r"\hline",
                                    *(
                                        " & ".join(tex(str(row[c])) for c in m.columns)
                                        + r" \\"
                                        for row in m.rows
                                    ),
                                    r"\end{tabular}",
                                    tex(after),
                                ]
                            )
                            break
                    else:
                        body.append(tex(line))
                    body.append("")
            (dest / "rebuttal.tex").write_text(
                "\n".join([*body, r"\end{document}", ""]), encoding="utf-8"
            )
        (dest / "summary.json").write_text(
            json.dumps(counts, indent=2) + "\n", encoding="utf-8"
        )
        dest.rename(out)
    return counts


def export_selected_replies(
    p: Project, out: Path, fmt: Format, targets: list[str]
) -> dict[str, int]:
    s = p.read()
    selected = set(targets)
    if missing := selected - s.drafts.keys():
        raise ValueError("Unknown draft target: " + ", ".join(sorted(missing)))
    # Coverage for the exported reviewers must come from replies in this pack.
    subset = s.model_copy(
        update={
            "drafts": {
                key: draft for key, draft in s.drafts.items() if key in selected
            },
            "issues": {
                key: issue
                for key, issue in s.issues.items()
                if issue.reviewer_id in selected
            },
        }
    )
    return _export_snapshot(p, out, fmt, subset)
