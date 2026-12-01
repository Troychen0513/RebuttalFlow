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
