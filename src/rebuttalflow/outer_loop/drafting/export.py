import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from rebuttalflow.controller.project import Project
from rebuttalflow.models.metric import MetricCard
from rebuttalflow.outer_loop.drafting.render import TOKEN, render
from rebuttalflow.outer_loop.linters import check

Format = Literal["openreview", "one-page-tex"]


def tex(text: str) -> str:
    special = {
        "\\": r"\textbackslash{}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return re.sub(r"[\\~^%&#_{}$]", lambda m: special.get(m[0], "\\" + m[0]), text)


def _tex_draft(template: str, metrics: dict[str, MetricCard]) -> str:
    parts = []
    start = 0
    for match in TOKEN.finditer(template):
        if not match["table"]:
            continue
        card = metrics[match["table"]]
        parts.append(tex(render(template[start : match.start()], metrics)[0]))
        parts.append(
            "\n".join(
                [
                    r"\begin{tabular}{" + "l" * len(card.columns) + "}",
                    " & ".join(tex(c) for c in card.columns) + r" \\",
                    r"\hline",
                    *(
                        " & ".join(tex(str(row[c])) for c in card.columns) + r" \\"
                        for row in card.rows
                    ),
                    r"\end{tabular}",
                ]
            )
        )
        start = match.end()
    parts.append(tex(render(template[start:], metrics)[0]))
    return "".join(parts)


def export_replies(p: Project, out: Path, fmt: Format) -> dict[str, int]:
    s = p.read()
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
                body.extend([_tex_draft(d.template_text, s.metrics), ""])
            (dest / "rebuttal.tex").write_text(
                "\n".join([*body, r"\end{document}", ""]), encoding="utf-8"
            )
        (dest / "summary.json").write_text(
            json.dumps(counts, indent=2) + "\n", encoding="utf-8"
        )
        dest.rename(out)
    return counts
