import re

AUTHOR_YEAR = re.compile(r"\b([A-Z][\w'-]+) et al\.\s*\((\d{4})\)", re.IGNORECASE)
VENUE_YEAR = re.compile(
    r"\b(?:ACL|CVPR|ICLR|ICML|NeurIPS|ICCV|ECCV)\s+20\d\d\b", re.IGNORECASE
)


def candidates(text: str) -> list[str]:
    patterns: list[str | re.Pattern[str]] = [
        r"https?://[^\s)\]>]+",
        r"(?<!\d)\b\d{4}\.\d{4,5}(?:v\d+)?\b",
        r'["“](?P<title>[^"“”\n]{4,200})["”]',
        AUTHOR_YEAR,
        VENUE_YEAR,
    ]
    found: dict[str, None] = {}
    for pattern in patterns:
        for m in re.finditer(pattern, text):
            s = (m.groupdict().get("title") or m[0]).rstrip(".,;")
            if "arxiv.org/abs/" in s:
                s = s.split("/abs/", 1)[1]
            found[s] = None
    return list(found)
