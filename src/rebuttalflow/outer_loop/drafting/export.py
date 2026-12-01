import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from rebuttalflow.controller.project import Project
from rebuttalflow.outer_loop.linters import check

Format = Literal["openreview", "one-page-tex"]


def tex(text: str) -> str:
    special = {
        "\\": r"\textbackslash{}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return re.sub(r"[\\~^%&#_{}$]", lambda m: special.get(m[0], "\\" + m[0]), text)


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
                body.extend([r"\paragraph{" + tex(k) + "}", tex(d.rendered_text)])
            (dest / "rebuttal.tex").write_text(
                "\n".join([*body, r"\end{document}", ""]), encoding="utf-8"
            )
        (dest / "summary.json").write_text(
            json.dumps(counts, indent=2) + "\n", encoding="utf-8"
        )
        dest.rename(out)
    return counts
