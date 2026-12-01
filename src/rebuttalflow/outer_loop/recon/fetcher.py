import json
import re
import time
from collections.abc import Callable
from datetime import date
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

Transport = Callable[[str, float], bytes]
ATOM = "{http://www.w3.org/2005/Atom}"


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


def probe(title: str, submitted: date | None, transport: Transport) -> dict[str, Any]:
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
    params = (
        {"id_list": ident[1]}
        if ident
        else {"search_query": 'ti:"' + title.replace('"', "") + '"'}
    )
    arxiv = get(
        "https://export.arxiv.org/api/query?" + urlencode({**params, "max_results": 1})
    )
    meta: dict[str, Any] = {}
    published = ""
    try:
        entry = ET.fromstring(arxiv).find(ATOM + "entry") if arxiv else None
        if entry is not None:
            name = " ".join(entry.findtext(ATOM + "title", "").split())
            url = entry.findtext(ATOM + "id", "")
            arxiv_id = url.rsplit("/", 1)[-1]
            if (ident and re.sub(r"v\d+$", "", arxiv_id) == ident[1]) or normalized(
                name
            ) == normalized(title):
                published = entry.findtext(ATOM + "published", "")[:10]
                meta = {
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
    except ET.ParseError:
        failed = True
    if not meta:
        fields = "title,authors,year,venue,externalIds,url,abstract,publicationDate,openAccessPdf"
        raw = get(
            "https://api.semanticscholar.org/graph/v1/paper/search?"
            + urlencode({"query": title, "limit": 3, "fields": fields})
        )
        try:
            for item in json.loads(raw or b'{"data":[]}')["data"]:
                aid = (item.get("externalIds") or {}).get("ArXiv")
                if normalized(item["title"]) != normalized(title) and not (
                    ident and aid == ident[1]
                ):
                    continue
                meta = {
                    "canonical_title": item["title"],
                    "authors": [a["name"] for a in item.get("authors", [])],
                    "year": item.get("year"),
                    "venue": item.get("venue"),
                    "arxiv_id": aid,
                    "url": (item.get("openAccessPdf") or {}).get("url")
                    or item.get("url"),
                    "abstract": item.get("abstract"),
                }
                published = item.get("publicationDate") or ""
                break
        except (KeyError, ValueError, TypeError, AttributeError):
            failed = True
    if not meta:
        return {"fetch_status": "partial" if failed else "not_found"}
    if published:
        try:
            day = date.fromisoformat(published)
            meta.update(
                year=day.year,
                first_public_date=day,
                is_contemporaneous=bool(
                    submitted and abs((submitted - day).days) <= 90
                ),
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
