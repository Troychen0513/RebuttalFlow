import pytest

from rebuttalflow.models.response import LockedSpan
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.drafting.export import export_replies
from rebuttalflow.outer_loop.drafting.render import count_openreview_chars


@pytest.mark.parametrize(
    "bad,code",
    [
        (r"See \cite{abc}", "latex_macro"),
        ("gain $x", "math_delimiter"),
        ("/Users/example/data", "local_path"),
        (r"C:\work\x", "local_path"),
        ("https://github.com/my-lab/code", "repository"),
        ("See TODO and ??", "placeholder"),
        ("|a|b|\n|1|2|", "table"),
        ("x" * 5001, "char_limit"),
    ],
)
def test_fault_matrix(project, bad, code):
    t = WorkspaceTools(project)
    t.save_draft("common", bad)
    r = t.check_preflight()
    assert not r["passed"] and code in {f["code"] for f in r["findings"]}


def test_squeeze_and_export(project, tmp_path):
    t = WorkspaceTools(project)
    assert count_openreview_chars("a\r\n😀") == 4
    t.save_draft(
        "common", "Accuracy 91%.", locked_spans=[LockedSpan(id="accuracy", text="91%")]
    )
    assert t.check_preflight("common", "Accuracy.")["missing_locked_spans"] == ["91%"]
    assert t.check_preflight()["passed"]
    out = tmp_path / "out"
    export_replies(project, out, "openreview")
    assert (out / "common.md").read_text() == "Accuracy 91%."
    assert (out / "summary.json").is_file()
    with pytest.raises(ValueError):
        export_replies(project, project.workspace.root / "drafts", "openreview")


def test_bound_table_tex_export(project, tmp_path):
    t = WorkspaceTools(project)
    (tmp_path / "m.json").write_text('{"gain":1.25}')
    t.bind_metric("M", "m.json", [])
    t.save_draft("common", "Summary: 90%.\n\n{{table:M}}")
    out = tmp_path / "tex"
    export_replies(project, out, "one-page-tex")
    result = (out / "rebuttal.tex").read_text()
    assert r"\begin{tabular}" in result and r"90\%" in result and "1.25" in result


def test_tex_converts_each_table_token_and_preserves_literal_tables(project, tmp_path):
    t = WorkspaceTools(project)
    for key, label in [("A", "ours_A"), ("B", "other&B")]:
        source = tmp_path / f"{key}.json"
        source.write_text('{"model": "' + label + '", "gain": 1.25}')
        t.bind_metric(key, source.name, [])
    literal = project.read().metrics["A"].markdown_table
    t.save_draft(
        "common",
        "{{table:B}}\nNext\n{{table:A}}\nRepeated\n{{table:B}}\n\n"
        + literal
        + "\n\nGain {{metric:A.gain:.1f}} (95%).",
    )
    out = tmp_path / "tex"
    export_replies(project, out, "one-page-tex")
    result = (out / "rebuttal.tex").read_text()
    blocks = result.split(r"\begin{tabular}")
    assert len(blocks) == 4
    assert [
        block.split(r"\end{tabular}")[0].splitlines()[-1] for block in blocks[1:]
    ] == [
        r"other\&B & 1.25 \\",
        r"ours\_A & 1.25 \\",
        r"other\&B & 1.25 \\",
    ]
    assert "|model|gain|\n|---|---|\n" + r"|ours\_A|1.25|" in result
    assert r"Gain 1.2 (95\%)." in result


def test_forbidden_terms_warnings_and_neutral_links(project):
    import yaml

    cfg = project.config()
    cfg.forbidden_terms = ["Example Lab"]
    (project.workspace.root / "config.yaml").write_text(
        yaml.safe_dump(cfg.model_dump(mode="json"))
    )
    t = WorkspaceTools(project)
    t.save_draft("common", "Example Lab: author@example.org. Our previous work [1].")
    assert {f["code"] for f in t.check_preflight()["findings"]} == {
        "forbidden_term",
        "email",
        "self_reference",
    }
    t.save_draft(
        "common", "We thank the reviewer. https://anonymous.4open.science/r/foo"
    )
    assert t.check_preflight()["passed"]


def test_no_export_of_empty_or_unsynced_draft(project, tmp_path):
    t = WorkspaceTools(project)
    t.save_draft("common", "  ")
    assert not t.check_preflight()["passed"]
    source = tmp_path / "x.json"
    source.write_text('{"gain":2}')
    t.bind_metric("M", "x.json", [])
    t.save_draft("common", "Gain: {{metric:M.gain}}")
    source.write_text('{"gain":3}')
    assert not t.check_preflight()["passed"]
    with pytest.raises(ValueError, match="unsynced_metric"):
        export_replies(project, tmp_path / "out", "openreview")
    assert not (tmp_path / "out").exists()


def test_mismatched_bound_render_is_blocking(project, tmp_path):
    from rebuttalflow.outer_loop.linters import check

    t = WorkspaceTools(project)
    (tmp_path / "m.json").write_text('{"score":1.234}')
    t.bind_metric("M", "m.json", [])
    t.save_draft("common", "Score: {{metric:M.score:.1f}}")
    assert t.check_preflight()["passed"]
    # Inject a bad projection without touching the workspace's event history.
    s = project.read()
    s.drafts["common"].rendered_text = "Score: 9.9"
    result = check(project, state=s)
    assert not result["passed"] and [
        (f["code"], f["severity"]) for f in result["findings"]
    ] == [("binding_mismatch", "error")]


def test_preflight_reads_shared_source_once_and_checks_each_binding(
    tmp_path, monkeypatch
):
    from pathlib import Path

    from rebuttalflow.controller.project import Project
    from rebuttalflow.outer_loop.ingestion.text import import_reviews

    reviews = tmp_path / "reviews.md"
    reviews.write_text("# R1\nOne?\n# R2\nTwo?\n")
    project = Project(tmp_path)
    project.init(review=import_reviews(reviews))
    tools = WorkspaceTools(project)
    source = tmp_path / "metrics.json"
    source.write_text('{"gain": 1}')
    tools.bind_metric("OLD", source.name, [])
    source.write_text('{"gain": 2}')
    tools.bind_metric("NEW", source.name, [])
    for target in ("R1", "R2"):
        tools.save_draft(target, "{{metric:OLD.gain}} and {{metric:NEW.gain}}")

    opened = []
    original = Path.open

    def track(path, *args, **kwargs):
        if path == source:
            opened.append(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", track)
    result = tools.check_preflight()
    assert opened == [source]
    assert [(f["target"], f["message"]) for f in result["findings"]] == [
        ("R1", "Run metric sync: OLD"),
        ("R2", "Run metric sync: OLD"),
    ]
    source.unlink()
    second = tools.check_preflight("R2")
    assert not second["passed"]
    assert {f["message"] for f in second["findings"]} == {
        "Run metric sync: OLD",
        "Run metric sync: NEW",
    }
