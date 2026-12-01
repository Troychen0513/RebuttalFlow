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


@pytest.mark.parametrize("provider", ["arxiv", "scholar"])
def test_title_fragment_checks_candidates_not_just_first(project, provider):
    from xml.etree import ElementTree as ET

    title = "Adaptive Retrieval for Long Context"
    names = ["Retrieval in Another Domain", title + ": A Matched Evaluation"]

    def transport(url, timeout):
        if "export.arxiv.org" in url:
            feed = ET.Element("feed", xmlns="http://www.w3.org/2005/Atom")
            for i, name in enumerate(names if provider == "arxiv" else []):
                entry = ET.SubElement(feed, "entry")
                ET.SubElement(entry, "title").text = name
                ET.SubElement(entry, "id").text = f"https://arxiv.org/abs/2501.0000{i}"
            return ET.tostring(feed)
        return json.dumps({"data": [{"title": n} for n in names]}).encode()

    assert (
        recon(project, [title], {}, True, None, transport)[0].canonical_title
        == names[1]
    )


def test_bare_venue_and_ambiguous_titles_are_not_paper_ids(project):
    venue = recon(
        project,
        ["CVPR 2025"],
        {},
        True,
        None,
        lambda *_: pytest.fail("venue alone is not a paper"),
    )[0]
    assert venue.fetch_status == "manual" and not venue.canonical_title

    def papers(url, timeout):
        if "export.arxiv.org" in url:
            return b"<feed/>"
        return json.dumps(
            {
                "data": [
                    {"title": "Efficient Retrieval for Long Context: " + suffix}
                    for suffix in ["Dataset A", "Dataset B"]
                ]
            }
        ).encode()

    ref = recon(
        project, ["Efficient Retrieval for Long Context"], {}, True, None, papers
    )[0]
    assert ref.fetch_status != "fetched" and not ref.canonical_title


@pytest.mark.parametrize(("total", "expected"), [(1, "A Unique Baseline"), (20, None)])
def test_author_year_needs_corroboration(project, total, expected):
    def provider(url, timeout):
        if "export.arxiv.org" not in url:
            return b'{"data":[]}'
        from urllib.parse import parse_qs, urlsplit

        assert "au:" in parse_qs(urlsplit(url).query)["search_query"][0]
        return f'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:os="http://a9.com/-/spec/opensearch/1.1/"><os:totalResults>{total}</os:totalResults><entry><id>https://arxiv.org/abs/2502.12345</id><title>A Unique Baseline</title><author><name>Mary Smith</name></author><published>2025-02-01</published></entry></feed>'.encode()

    ref = recon(project, ["Smith et al. (2025)"], {}, True, None, provider)[0]
    assert ref.canonical_title == expected


@pytest.mark.parametrize(
    ("offset", "expected"), [(-91, False), (-90, True), (0, True), (130, True)]
)
def test_contemporaneous_first_fetch_and_cached_reclassification(
    project, offset, expected
):
    from datetime import timedelta

    published = date(2025, 5, 1)
    submitted = published - timedelta(days=offset)

    def metadata(url, timeout):
        return b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>https://arxiv.org/abs/2505.12345</id><title>Reference</title><published>2025-05-01</published></entry></feed>'

    r = recon(project, ["Reference"], {}, True, submitted, metadata)[0]
    assert r.is_contemporaneous is expected
    cached = recon(
        project,
        ["Reference"],
        {},
        True,
        published - timedelta(days=200),
        lambda *_: pytest.fail("cache miss"),
    )[0]
    assert cached.is_contemporaneous


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Efficient Retrival with Encoder v2", True),
        ("Efficient Retrieval with Encoder v3", False),
        ("Efficient Retrieval without Encoder v2", False),
    ],
)
def test_typos_do_not_override_variant_identity(project, query, expected):
    name = "Efficient Retrieval with Encoder v2"

    def provider(url, timeout):
        return (
            b"<feed/>"
            if "export.arxiv.org" in url
            else json.dumps({"data": [{"title": name}]}).encode()
        )

    ref = recon(project, [query], {}, True, None, provider)[0]
    assert (ref.canonical_title == name) is expected
