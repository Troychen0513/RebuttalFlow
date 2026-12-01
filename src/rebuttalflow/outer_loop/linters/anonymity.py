import re

from rebuttalflow.models.workspace import WorkspaceConfig


def anonymity(text: str, cfg: WorkspaceConfig) -> list[tuple[str, str]]:
    if not cfg.anonymous:
        return []
    checks = {
        "email": r"[\w.%+-]+@[\w.-]+\.[A-Za-z]{2,}",
        "local_path": r"(?:/(?:Users|home)/[^\s]+|\b[A-Za-z]:\\[^\s]+)",
        "repository": r"\bgithub\.com/[\w.-]+/[\w.-]+",
        "self_reference": r"\bour (?:own |previous |prior )work\s*\[\d+",
    }
    result = [
        (code, "Check anonymity: " + m[0])
        for code, pattern in checks.items()
        if (m := re.search(pattern, text, re.IGNORECASE))
    ]
    for term in cfg.forbidden_terms:
        if term.strip() and term.casefold() in text.casefold():
            result.append(("forbidden_term", term))
    return result
