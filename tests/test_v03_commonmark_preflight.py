import pytest

from rebuttalflow.orchestrator.native import WorkspaceTools


@pytest.mark.parametrize(
    "body",
    [
        "~~~text\n$ a literal marker\n| an example line |\n~~~\n\nThe formula is $a+b$.",
        "````\n```inner\n$$ literal marker\n```\n````\n\nThe formula is $a+b$.",
        "A literal example follows.\n\n    $ a marker\n    | an example line |\n\nThe formula is $a+b$.",
        "Use `echo\n$ shell-marker` before comparing $a+b$.",
    ],
)
def test_markdown_code_does_not_create_math_or_table_findings(project, body):
    t = WorkspaceTools(project)
    t.save_draft("common", body)
    assert t.check_preflight()["passed"]


def test_code_mask_preserves_math_and_table_errors_in_the_reply(project):
    t = WorkspaceTools(project)
    t.save_draft("common", "~~~text\n$ literal\n~~~\n\nGain $x\n\n|a|b|\n|1|2|")
    assert {f["code"] for f in t.check_preflight()["findings"]} == {
        "math_delimiter",
        "table",
    }


def test_unmatched_backticks_in_separate_paragraphs_do_not_hide_a_math_error(project):
    t = WorkspaceTools(project)
    t.save_draft("common", "An unfinished `example.\n\nMalformed $a formula and a `.")
    assert [f["code"] for f in t.check_preflight()["findings"]] == ["math_delimiter"]
