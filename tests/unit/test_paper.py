import hashlib

import pytest

from rebuttalflow.controller.paper_ctrl import intact
from rebuttalflow.controller.project import StateError
from rebuttalflow.controller.responses import AuditInput
from rebuttalflow.controller.task_ctrl import Intent
from rebuttalflow.models.response import RegisteredDraft
from rebuttalflow.models.review import ArchiveEntry
from rebuttalflow.outer_loop.linters.consistency import consistency
from rebuttalflow.outer_loop.paper import compile_paper, labels


def test_aux_labels_balanced_title_and_anchor():
    parsed = labels(r"\newlabel{arbitrary}{{2.1}{3}{Nested {title}}{table.2.1}{}}")
    assert parsed["arbitrary"].kind == "table"
    assert parsed["arbitrary"].number == "2.1"


def test_paper_artifacts_versions_and_authoritative_references(golden):
    p = golden
    intent = Intent("controller", "paper test")

    class Compiler:
        warnings = False

        def compile(self, source, main, out, old):
            assert old is not None and (old / main).is_file()
            (out / "main.aux").write_text("\\@input{part.aux}\n")
            (out / "part.aux").write_text(
                "\\newlabel{tab:toy}{{2}{1}}\n\\newlabel{custom}{{3.2}{4}{T}{equation.3.2}{}}\n"
            )
            (out / "main.pdf").write_bytes(b"%PDF-1.5 toy")
            (out / "rebuttal-changes.pdf").write_bytes(b"%PDF-1.5 changes")
            (source / "rebuttal-changes.tex").write_text("diff")
            return (
                True,
                "LaTeX Warning: Citation 'missing' undefined"
                if self.warnings
                else "compiled",
            )

    compiler = Compiler()
    assert compile_paper(p, Intent("controller", "dry", True))["dry_run"]
    b = compile_paper(
        p, intent, compiler=compiler, diff_base="HEAD", expected_version=0
    )
    assert (
        b.revision_highlights
        and b.pdf_sha256 == "sha256:" + hashlib.sha256(b"%PDF-1.5 toy").hexdigest()
    )
    assert (
        set(b.aux_labels_index) == {"tab:toy", "custom"}
        and b.paper_git_commit == b.diff_base
    )
    assert (
        intact(p.workspace, b)
        and (p.workspace.root / f"paper/{b.build_id}/changes.pdf").exists()
    )
    with pytest.raises(StateError, match="version"):
        compile_paper(p, intent, compiler=compiler, expected_version=0)

    def lint(text, build, bind):
        d = RegisteredDraft(
            block_id="b",
            target_reviewer="general",
            issue_ids=["R"],
            draft_path="b.md",
            version=1,
            text=text,
            pdf_hash=bind,
        )
        a = ArchiveEntry(
            snapshot_id="snapshot_20261129_120000",
            fetched_at="2026-11-29T12:00:00Z",
            forum_id="f",
            source="local",
            note_hashes={},
            raw_hash="r",
            rules_hash="s",
            reviewers={},
        )
        return {
            f.rule
            for f in consistency(
                AuditInput(
                    p.validate_config().venue,
                    a,
                    {},
                    [d],
                    {"b": text},
                    {},
                    True,
                    build,
                    intact(p.workspace, build),
                )
            )
        }

    assert not lint(r"Table 2, Eq. (3.2), \ref{tab:toy}.", b, b.pdf_sha256)
    assert lint(r"Figure~\ref{tab:toy} and \eqref{tab:toy}.", b, b.pdf_sha256) == {
        "latex_ref_linter"
    }
    assert lint(r"Figure 2, \ref{absent}. We outperform the baseline.", b, None) == {
        "latex_ref_linter",
        "version_sync_linter",
        "evidence_ref_linter",
    }
    (p.workspace.root / f"paper/{b.build_id}/paper.pdf").write_bytes(b"edited")
    assert "latex_build_linter" in lint("Table 2", b, b.pdf_sha256)
    compiler.warnings = True
    bad = compile_paper(p, intent, compiler=compiler, diff_base="HEAD")
    assert bad.diagnostics and "latex_build_linter" in lint(
        "Table 2", bad, bad.pdf_sha256
    )


@pytest.mark.parametrize(
    "data",
    [
        r"\newlabel{x}{{1}}",
        r"\newlabel{x}{{1}{1}",
        "\\newlabel{x}{{1}{1}}\n\\newlabel{x}{{2}{2}}",
    ],
)
def test_invalid_aux_is_not_silently_accepted(data):
    with pytest.raises(ValueError):
        labels(data)
