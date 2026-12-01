import json
from datetime import date

import pytest

from rebuttalflow.outer_loop.recon.extractor import candidates
from rebuttalflow.outer_loop.recon.store import recon


def test_candidates():
    found = candidates(
        'Compare "A New Baseline", Li et al. (2025), arXiv:2501.01234, CVPR 2025.'
    )
    assert {"A New Baseline", "Li et al. (2025)", "2501.01234", "CVPR 2025"} <= set(
        found
    )


@pytest.mark.parametrize("code", [True, False])
def test_recon_and_cache(project, code):
    def transport(url, timeout):
        assert 0 < timeout <= 8
        if "export.arxiv.org" in url:
            return (
                '<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>https://arxiv.org/abs/2501.01234</id><title>A New Baseline</title><author><name>A Li</name></author><published>2025-01-12T00:00:00Z</published><summary>'
                + ("Code: https://github.com/demo/repo" if code else "No link.")
                + "</summary></entry></feed>"
            ).encode()
        if "api.github.com" in url:
            return b'{"stargazers_count":12,"updated_at":"2025-02-01"}'
        return b'{"data":[]}'

    refs = recon(project, ["A New Baseline"], {}, True, date(2025, 3, 1), transport)
    r = refs[0]
    assert (
        r.is_contemporaneous
        and r.has_public_code is code
        and r.fetch_status == "fetched"
    )
    assert r.repo_stars == (12 if code else None)
    path = project.workspace.root / "refs/REF-01.md"
    assert "A Li" in path.read_text() and json.loads(
        (path.parent / "index.json").read_text()
    )
    path.unlink()
    project.rebuild()
    assert "BibTeX" in path.read_text()
    assert (
        recon(
            project,
            ["A New Baseline"],
            {},
            True,
            None,
            lambda *_: pytest.fail("cache miss"),
        )[0]
        == r
    )


def test_timeout_and_offline(project):
    def timeout(*args):
        raise TimeoutError()

    r = recon(project, ["No data"], {}, True, None, timeout)[0]
    assert r.fetch_status == "partial" and not r.has_public_code
    assert (
        recon(project, ["Manual"], {}, False, None, lambda *_: pytest.fail("network"))[
            0
        ].fetch_status
        == "manual"
    )


def test_scholar_fallback_and_identity(project):
    def transport(url, timeout):
        if "arxiv" in url:
            return b"<feed/>"
        return json.dumps(
            {
                "data": [
                    {"title": "Wrong paper"},
                    {
                        "title": "Precise Title",
                        "year": 2021,
                        "authors": [{"name": "B"}],
                        "venue": "ACL",
                        "externalIds": {},
                    },
                ]
            }
        ).encode()

    result = recon(
        project, ["Precise Title", "An unrelated title"], {}, True, None, transport
    )
    assert result[0].canonical_title == "Precise Title" and result[0].venue == "ACL"
    assert result[1].fetch_status == "not_found"
