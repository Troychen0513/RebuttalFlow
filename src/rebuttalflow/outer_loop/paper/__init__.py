"""Compile a clean Git snapshot in scratch space; never execute TeX in the author's tree."""

import os
import re
import signal
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from typing import Protocol
from uuid import uuid4

from rebuttalflow.controller.paper_ctrl import checksum, record
from rebuttalflow.controller.project import Project
from rebuttalflow.controller.reviews import check_version
from rebuttalflow.controller.task_ctrl import Intent, problem
from rebuttalflow.models.paper import Label, PaperBuild


def group(text: str, start: int) -> tuple[str, int]:
    while start < len(text) and text[start].isspace():
        start += 1
    if start >= len(text) or text[start] != "{":
        raise ValueError("malformed AUX group")
    depth = 1
    i = start + 1
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        depth += (text[i] == "{") - (text[i] == "}")
        if not depth:
            return text[start + 1 : i], i + 1
        i += 1
    raise ValueError("unterminated AUX group")


def labels(text: str) -> dict[str, Label]:
    result = {}
    for m in re.finditer(r"(?m)^\s*\\newlabel(?=\s*\{)", text):
        key, pos = group(text, m.end())
        row, _ = group(text, pos)
        fields = []
        pos = 0
        while pos < len(row.rstrip()):
            val, pos = group(row, pos)
            fields.append(val)
        if len(fields) < 2:
            raise ValueError("incomplete AUX label " + key)
        anchor = fields[3].split(".")[0] if len(fields) > 3 else ""
        types = {
            "section": "section",
            "subsection": "section",
            "subsubsection": "section",
            "chapter": "section",
            "sec": "section",
            "table": "table",
            "tab": "table",
            "figure": "figure",
            "fig": "figure",
            "equation": "equation",
            "eq": "equation",
        }
        kind = types.get(anchor) or types.get(key.split(":")[0], "other")
        if key in result:
            raise ValueError("duplicate AUX label " + key)
        result[key] = Label.model_validate({"kind": kind, "number": fields[0]})
    return result


def aux_tree(path: Path, root: Path, visited: set[Path]) -> str:
    path = path.resolve()
    if not path.is_relative_to(root) or path.suffix != ".aux" or path in visited:
        raise ValueError("invalid recursive AUX input")
    visited.add(path)
    text = path.read_text(encoding="utf-8")
    return (
        text
        + "\n"
        + "".join(
            aux_tree(root / p, root, visited)
            for p in re.findall(r"(?m)^\\@input\{([^{}]+)\}", text)
        )
    )


def git(cwd: Path, *args: str) -> bytes:
    p = subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        check=False,
        timeout=30,
        env={
            "PATH": os.defpath + ":" + os.environ.get("PATH", ""),
            "GIT_NO_REPLACE_OBJECTS": "1",
            "GIT_TERMINAL_PROMPT": "0",
        },
    )
    if p.returncode:
        raise problem("paper.git", p.stderr.decode(errors="replace").strip(), 2)
    return p.stdout


def manuscript_diff(
    paper: Path, base: str, result: str | None
) -> tuple[str, str | None, list[str], str]:
    """Capture one tracked diff, relative to the paper root; no checkout or build."""

    def resolve(ref: str) -> str:
        return (
            git(paper, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
            .decode()
            .strip()
        )

    left, right = resolve(base), resolve(result) if result else None
    args = [
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
        "--relative",
        "--binary",
        "--numstat",
        "-z",
        "--patch",
        left,
        *([right] if right else []),
        "--",
        ".",
        ":(exclude).rebuttal/**",
    ]
    raw = git(paper, *args)
    if not raw:
        raise problem(
            "paper.git", "No tracked manuscript changes in the selected range", 2
        )
    # --no-renames gives one NUL-delimited numstat entry per path; both lists
    # come from the same Git invocation even if the working tree is being edited.
    stats, _, patch = raw.partition(b"\0\0")
    try:
        return (
            left,
            right,
            [row.split(b"\t", 2)[2].decode() for row in stats.split(b"\0")],
            patch.decode(),
        )
    except UnicodeError as exc:
        raise problem(
            "paper.git", "Use a manual note for a non-UTF-8 manuscript diff", 2
        ) from exc


def sync_manuscript(
    project: Project,
    change_id: str,
    summary: str,
    issues: list[str],
    strategies: list[str],
    base: str | None,
    result: str | None,
    version: int,
    actor: str,
    reason: str,
    dry: bool,
) -> object:
    from rebuttalflow.controller.domain import Domain

    data: dict[str, object] = {
        "change_id": change_id,
        "summary": summary,
        "issue_ids": issues,
        "strategy_ids": strategies,
        "source_mode": "manual_note",
    }
    patch = None
    if base or result:
        paper = (
            project.workspace.project_dir / project.validate_config().paths.paper_root
        )
        left, right, names, patch = manuscript_diff(paper, base or "HEAD", result)
        data.update(
            source_mode="git_sync",
            base_commit=left,
            result_commit=right,
            changed_paths=names,
            diff_ref=f"manuscript/changes/{change_id}.v{version + 1}.diff",
        )
    return Domain(project).propose(
        "manuscript_change", data, version, actor, reason, dry_run=dry, diff=patch
    )


def checkout(paper: Path, ref: str, dest: Path) -> str:
    commit = (
        git(paper, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
        .decode()
        .strip()
    )
    prefix = git(paper, "rev-parse", "--show-prefix").decode().strip().rstrip("/")
    tree = commit + (":" + prefix if prefix else "")
    dest.mkdir()
    for entry in git(paper, "ls-tree", "-rz", tree).split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        rel = Path(os.fsdecode(name))
        mode, _, oid = meta.split()
        if any(p.startswith(".") for p in rel.parts):
            continue
        if mode not in {b"100644", b"100755"} or rel.is_absolute() or ".." in rel.parts:
            raise problem("paper.source", f"Unsupported Git entry {rel}", 2)
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(git(paper, "cat-file", "blob", oid.decode()))
    return commit


class LatexCompiler(Protocol):
    def compile(
        self, source: Path, main: Path, out: Path, old: Path | None
    ) -> tuple[bool, str]: ...


def tool(argv: list[str], cwd: Path, home: Path) -> tuple[int, bytes, bytes]:
    child = subprocess.Popen(
        argv,
        cwd=cwd,
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={
            "PATH": os.pathsep.join(p for p in os.get_exec_path() if os.path.isabs(p)),
            "HOME": str(home),
            "TMPDIR": str(home),
            "openout_any": "p",
            "openin_any": "p",
        },
    )
    try:
        stdout, stderr = child.communicate(timeout=120)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGKILL)
        stdout, stderr = child.communicate()
        return 124, stdout, stderr + b"\nCompilation timed out."
    return child.returncode, stdout, stderr


class LatexmkCompiler:
    def compile(
        self, source: Path, main: Path, out: Path, old: Path | None
    ) -> tuple[bool, str]:
        args = [
            "latexmk",
            "-norc",
            "-pdf",
            "-no-shell-escape",
            "-interaction=nonstopmode",
            "-halt-on-error",
            f"-outdir={out}",
        ]
        code, stdout, stderr = tool([*args, "./" + str(main)], source, out.parent)
        log = (stdout + stderr).decode(errors="replace")
        engine_log = out / (main.stem + ".log")
        if engine_log.is_file():
            log += "\n" + engine_log.read_text(errors="replace")
        if code == 0 and old:
            diff, body, errors = tool(
                ["latexdiff", "--flatten", str(old / main), str(source / main)],
                source,
                out.parent,
            )
            log += "\n" + errors.decode(errors="replace")
            if diff:
                return False, log
            (source / "rebuttal-changes.tex").write_bytes(body)
            code, msg, err = tool([*args, "rebuttal-changes.tex"], source, out.parent)
            log += "\n" + (msg + err).decode(errors="replace")
        return code == 0, log


def compile_paper(
    project: Project,
    intent: Intent,
    *,
    compiler: LatexCompiler | None = None,
    diff_base: str | None = None,
    expected_version: int | None = None,
) -> PaperBuild | dict[str, object]:
    cfg = project.validate_config().paths
    if not cfg.main_tex:
        raise problem(
            "paths.main_tex",
            "Configure the main TeX file and commit the paper sources",
            2,
        )
    paper = (project.workspace.project_dir / cfg.paper_root).resolve()
    main = Path(cfg.main_tex)
    if main.is_absolute() or ".." in main.parts or main.suffix != ".tex":
        raise problem("paths.main_tex", "Use a repository-relative .tex file", 2)
    with project.session(dry_run=intent.dry) as s:
        version = len(s.research.builds)
        if expected_version is not None:
            check_version(version, expected_version, "paper")
    if intent.dry:
        return {"dry_run": True, "main": str(main), "next_version": version + 1}
    changes = git(
        paper, "diff", "--relative", "--name-only", "-z", "HEAD", "--", "."
    ) + git(paper, "ls-files", "--others", "--exclude-standard", "-z", "--", ".")
    dirty = [
        p
        for name in changes.split(b"\0")
        if name
        and (p := Path(os.fsdecode(name))).suffix.lower()
        in {".tex", ".bib", ".cls", ".sty", ".bst"}
        and ".rebuttal" not in p.parts
    ]
    if dirty:
        raise problem(
            "paper.source",
            f"Commit the changed paper inputs before compiling: {', '.join(map(str, dirty))}",
            2,
        )
    with TemporaryDirectory(prefix="rebuttal-paper-") as tmp:
        root = Path(tmp).resolve()
        source, out, archive = root / "src", root / "out", root / "archive"
        out.mkdir()
        archive.mkdir()
        commit = checkout(paper, "HEAD", source)
        if not (source / main).is_file():
            raise problem(
                "paper.source",
                "Commit the configured main TeX file before compiling",
                2,
            )
        old = root / "old" if diff_base else None
        previous = checkout(paper, diff_base, old) if diff_base and old else None
        if previous:
            (archive / "source.diff").write_bytes(
                git(
                    paper,
                    "diff",
                    "--no-ext-diff",
                    "--no-textconv",
                    previous,
                    commit,
                    "--",
                    ".",
                )
            )
        index = {}
        notes: list[str] = []
        pdf_hash = None
        log = ""
        try:
            ok, log = (compiler or LatexmkCompiler()).compile(source, main, out, old)
            # latexmk's transcript includes provisional warnings from earlier passes.
            # The final engine log corresponds to the PDF being registered.
            final_log = out / (main.stem + ".log")
            diagnostics_log = (
                final_log.read_text(errors="replace") if final_log.is_file() else log
            )
            notes.extend(
                line
                for line in diagnostics_log.splitlines()
                if re.search(
                    r"undefined (?:references?|citations?)|(?:reference|citation).*undefined|\?\?",
                    line,
                    re.IGNORECASE,
                )
            )
            if ok:
                pdf = out / (main.stem + ".pdf")
                if pdf.is_symlink() or not pdf.read_bytes().startswith(b"%PDF-"):
                    raise ValueError("Missing or invalid compiled PDF")
                aux = aux_tree(out / (main.stem + ".aux"), out, set())
                index = labels(aux)
                (archive / "paper.aux").write_text(aux)
                copyfile(pdf, archive / "paper.pdf")
                if old:
                    copyfile(out / "rebuttal-changes.pdf", archive / "changes.pdf")
                    copyfile(source / "rebuttal-changes.tex", archive / "changes.tex")
                pdf_hash = checksum(pdf)
            else:
                notes.append("Compiler failed; inspect compile.log.")
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            notes.append(str(exc))
            ok = False
        (archive / "compile.log").write_text(log + "\n" + "\n".join(notes))
        build = PaperBuild(
            version=version + 1,
            build_id="build_" + uuid4().hex,
            paper_git_commit=commit,
            pdf_sha256=pdf_hash,
            compiled_at=datetime.now(UTC),
            succeeded=ok,
            aux_labels_index=index,
            diagnostics=notes,
            diff_base=previous,
            revision_highlights=any(
                re.search(r"\\rev\s*\{", p.read_text(errors="replace"))
                for p in source.rglob("*.tex")
            ),
        )
        return record(project, build, archive, intent)
