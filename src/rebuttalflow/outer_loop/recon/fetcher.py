import json
import re
import time
from collections.abc import Callable
from datetime import date
from difflib import SequenceMatcher
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

from rebuttalflow.outer_loop.recon.extractor import AUTHOR_YEAR, VENUE_YEAR

Transport = Callable[[str, float], bytes]
ATOM = "{http://www.w3.org/2005/Atom}"
TITLE_STOPWORDS = frozenset(
    ["a", "an", "the", "and", "of", "for", "on", "in", "to", "with"]
)


_backoff: dict[str, float] = {}


def http(url: str, timeout: float) -> bytes:
    req = Request(
        url, headers={"User-Agent": "RebuttalFlow/0.3 (read-only reference lookup)"}
    )
    host = req.host
    if time.monotonic() < _backoff.get(host, 0):
        raise TimeoutError("Provider rate limit; try later")
    try:
        with urlopen(req, timeout=timeout) as response:
            body: bytes = response.read(1_000_001)
    except HTTPError as exc:
        if exc.code == 429:
            delay = exc.headers.get("Retry-After", "60")
            _backoff[host] = time.monotonic() + min(
                3600, int(delay) if delay.isdigit() else 60
            )
        raise
    if len(body) > 1_000_000:
        raise ValueError("Metadata response too large")
    return body


def normalized(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def contemporaneous(published: date, submitted: date) -> bool:
    return (submitted - published).days <= 90


def title_rank(query: str, title: str) -> int:
    q, t = normalized(query), normalized(title)
    if not q or not t:
        return 0
    if q == t:
        return 2
    words = set(q.split()) - TITLE_STOPWORDS
    if len(words) < 3 or not words.intersection(t.split()):
        return 0
    # For typos, do not conflate variants such as v2/v3 or with/without.
    if re.findall(r"\d+", q) != re.findall(r"\d+", t) or any(
        (w in q.split()) != (w in t.split()) for w in ("without", "not", "no")
    ):
        return 0
    if f" {q} " in f" {t} ":
        return 1
    left, right = q.split(), t.split()
    return int(
        len(left) == len(right)
        and all(
            a == b or SequenceMatcher(None, a, b).ratio() >= 0.85
            for a, b in zip(left, right, strict=True)
        )
    )


def choose(
    query: str, papers: list[dict[str, Any]], ident: str | None, total: int | None
) -> dict[str, Any]:
    author = AUTHOR_YEAR.fullmatch(query)
    ranked = []
    for paper in papers:
        if ident:
            rank = int(re.sub(r"v\d+$", "", paper.get("arxiv_id") or "") == ident)
        elif author:
            authors = paper.get("authors") or []
            rank = int(
                bool(authors)
                and (" " + normalized(authors[0])).endswith(" " + normalized(author[1]))
                and str(paper.get("year")) == author[2]
            )
        else:
            rank = title_rank(query, paper["canonical_title"])
        if rank:
            ranked.append((rank, paper))
    if not ranked:
        return {}
    best = max(rank for rank, _ in ranked)
    matches = [p for rank, p in ranked if rank == best]
    if len(matches) != 1 or (author and total != len(papers)):
        return {"fetch_status": "manual"}
    return matches[0]


def probe(title: str, submitted: date | None, transport: Transport) -> dict[str, Any]:
    title = title.strip()
    if VENUE_YEAR.fullmatch(title):
        return {"fetch_status": "manual"}
    end = time.monotonic() + 8
    failed = False
    cooled: set[str] = set()

    def get(url: str) -> bytes:
        nonlocal failed
        host = url.split("/")[2]
        left = end - time.monotonic()
        if left <= 0 or host in cooled:
            failed = True
            return b""
        try:
            return transport(url, left)
        except HTTPError as exc:
            if exc.code == 429:
                cooled.add(host)
            failed = True
        except (OSError, ValueError):
            failed = True
        return b""

    ident = re.fullmatch(
        r"(?:https?://arxiv.org/abs/)?(\d{4}\.\d{4,5})(?:v\d+)?", title
    )
    author = AUTHOR_YEAR.fullmatch(title)
    if ident:
        params = {"id_list": ident[1]}
    elif author:
        name, year = author.groups()
        params = {
            "search_query": f'au:"{name}" AND submittedDate:[{year}01010000 TO {year}12312359]'
        }
    else:
        words = normalized(title).split()[:20]
        params = {
            "search_query": " AND ".join(
                'ti:"' + w + '"' for w in words if w not in TITLE_STOPWORDS
            )
            or 'ti:"' + normalized(title) + '"'
        }
    arxiv = get(
        "https://export.arxiv.org/api/query?"
        + urlencode({**params, "max_results": 5, "sortBy": "relevance"})
    )
    meta: dict[str, Any] = {}
    try:
        feed = ET.fromstring(arxiv) if arxiv else None
        papers: list[dict[str, Any]] = []
        for entry in feed.findall(ATOM + "entry") if feed is not None else []:
            name = " ".join(entry.findtext(ATOM + "title", "").split())
            url = entry.findtext(ATOM + "id", "")
            arxiv_id = url.rsplit("/", 1)[-1]
            published = entry.findtext(ATOM + "published", "")[:10]
            papers.append(
                {
                    "published": published,
                    "year": int(published[:4]) if published[:4].isdigit() else None,
                    "canonical_title": name,
                    "url": next(
                        (
                            link.get("href")
                            for link in entry.findall(ATOM + "link")
                            if link.get("type") == "application/pdf"
                            and link.get("href")
                        ),
                        url,
                    ),
                    "venue": entry.findtext(
                        "{http://arxiv.org/schemas/atom}journal_ref"
                    )
                    or "arXiv",
                    "arxiv_id": arxiv_id,
                    "authors": [
                        e.text
                        for e in entry.findall(ATOM + "author/" + ATOM + "name")
                        if e.text
                    ],
                    "abstract": entry.findtext(ATOM + "summary", "").strip(),
                }
            )
        raw_total = (
            feed.findtext("{http://a9.com/-/spec/opensearch/1.1/}totalResults", "")
            if feed is not None
            else ""
        )
        meta = choose(
            title,
            papers,
            ident[1] if ident else None,
            int(raw_total) if raw_total.isdigit() else None,
        )
    except ET.ParseError:
        failed = True
    if not meta:
        fields = "title,authors,year,venue,externalIds,url,abstract,publicationDate,openAccessPdf"
        raw = get(
            "https://api.semanticscholar.org/graph/v1/paper/search?"
            + urlencode({"query": title, "limit": 3, "fields": fields})
        )
        try:
            response = json.loads(raw or b'{"data":[]}')
            papers = []
            for item in response["data"]:
                aid = (item.get("externalIds") or {}).get("ArXiv")
                papers.append(
                    {
                        "published": item.get("publicationDate") or "",
                        "canonical_title": item["title"],
                        "authors": [a["name"] for a in item.get("authors", [])],
                        "year": item.get("year"),
                        "venue": item.get("venue"),
                        "arxiv_id": aid,
                        "url": (item.get("openAccessPdf") or {}).get("url")
                        or item.get("url"),
                        "abstract": item.get("abstract"),
                    }
                )
            meta = choose(
                title, papers, ident[1] if ident else None, response.get("total")
            )
        except (KeyError, ValueError, TypeError, AttributeError):
            failed = True
    if not meta:
        return {
            "fetch_status": "partial" if failed else "manual" if author else "not_found"
        }
    if meta.get("fetch_status") == "manual":
        return meta
    published = meta.pop("published")
    if published:
        try:
            day = date.fromisoformat(published)
            meta.update(
                year=day.year,
                first_public_date=day,
                is_contemporaneous=bool(submitted and contemporaneous(day, submitted)),
            )
        except ValueError:
            failed = True
    repo = re.search(
        r"(?:our (?:implementation|repository)|(?:source )?code|implementation)\b[^.!?\n]{0,85}?https://github\.com/([\w.-]+/[\w.-]+)",
        meta.get("abstract") or "",
        re.IGNORECASE,
    )
    if repo:
        slug = repo[1].rstrip(".")
        if all(x not in {"", ".", ".."} for x in slug.split("/")):
            raw = get("https://api.github.com/repos/" + slug)
            try:
                info = json.loads(raw)
                meta.update(
                    repo_url="https://github.com/" + slug,
                    repo_stars=int(info["stargazers_count"]),
                    repo_updated_at=info.get("updated_at"),
                    has_public_code=True,
                )
            except (KeyError, TypeError, ValueError):
                failed = True
    return {**meta, "fetch_status": "partial" if failed else "fetched"}
