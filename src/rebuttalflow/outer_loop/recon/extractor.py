import re


def candidates(text: str) -> list[str]:
    patterns = [
        r"https?://[^\s)\]>]+",
        r"(?<!\d)\b\d{4}\.\d{4,5}(?:v\d+)?\b",
        r'["“]([^"“”\n]{4,200})["”]',
        r"\b[A-Z][\w-]+ et al\.\s*\(\d{4}\)",
        r"\b(?:ACL|CVPR|ICLR|ICML|NeurIPS|ICCV|ECCV)\s+20\d\d\b",
    ]
    found: dict[str, None] = {}
    for pattern in patterns:
        for m in re.finditer(pattern, text):
            s = (m[1] if m.lastindex else m[0]).rstrip(".,;")
            if "arxiv.org/abs/" in s:
                s = s.split("/abs/", 1)[1]
            found[s] = None
    return list(found)
