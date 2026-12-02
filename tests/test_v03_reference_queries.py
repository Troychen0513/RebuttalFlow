from rebuttalflow.controller.project import Project
from rebuttalflow.orchestrator.native import WorkspaceTools
from rebuttalflow.outer_loop.ingestion.text import import_reviews
from rebuttalflow.outer_loop.recon.store import recon


def test_recon_queries_once_and_merges_equivalent_titles_and_issue_links(tmp_path):
    reviews = tmp_path / "reviews.md"
    reviews.write_text(
        "# R1\nAdd the comparison.\n# R2\nCheck a better baseline.", encoding="utf-8"
    )
    p = Project(tmp_path)
    p.init(review=import_reviews(reviews))
    t = WorkspaceTools(p)
    for owner, quote in [
        ("R1", "Add the comparison."),
        ("R2", "Check a better baseline."),
    ]:
        t.upsert_issues(
            [
                {
                    "id": owner + "-W1",
                    "reviewer_id": owner,
                    "original_quote": quote,
                    "summary": "Compare the cited work",
                    "action_type": "citation_diff",
                }
            ]
        )
    normal, variant = "Shared Retrieval Baseline", " shared  RETRIEVAL\tBASELINE "
    calls = []

    def transport(url, timeout):
        calls.append(url)
        return (
            b'<feed xmlns="http://www.w3.org/2005/Atom"><entry>'
            b"<id>https://arxiv.org/abs/2601.01234</id>"
            b"<title>Shared Retrieval Baseline</title></entry></feed>"
        )

    result = recon(
        p,
        [normal, variant],
        {normal: ["R1-W1"], variant: ["R2-W1"]},
        True,
        transport=transport,
    )
    assert len(calls) == len(result) == 1
    card = result[0]
    assert card.fetch_status == "fetched" and card.query_title == normal
    assert card.mentioned_by == ["R1-W1", "R2-W1"]
    assert {tuple(i.ref_ids) for i in p.rebuild().issues.values()} == {(card.ref_id,)}
    events = p.workspace.log.read_bytes()
    assert recon(p, [variant], {}, True, transport=transport) == [card]
    assert len(calls) == 1 and p.workspace.log.read_bytes() == events
