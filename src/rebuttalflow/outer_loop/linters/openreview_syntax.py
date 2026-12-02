import re

from markdown_it import MarkdownIt

MARKDOWN = MarkdownIt("commonmark")
INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)", re.DOTALL)


def _outside_code(text: str) -> str:
    lines = re.split(r"\r\n?|\n", text)
    for token in MARKDOWN.parse(text):
        if token.map is None:
            continue
        start, end = token.map
        if token.type in {"fence", "code_block"}:
            lines[start:end] = [""] * (end - start)
        elif token.type == "inline":
            prose = INLINE_CODE.sub(
                lambda match: "\n" * match[0].count("\n"), "\n".join(lines[start:end])
            )
            lines[start:end] = prose.split("\n")
    return "\n".join(lines)


def syntax(text: str) -> list[tuple[str, str]]:
    findings = []
    if re.search(r"\\(?:cite[pt]?|eqref|ref|textbf|textit|begin|end)\s*\{", text):
        findings.append(
            ("latex_macro", "Replace manuscript-only LaTeX with OpenReview Markdown.")
        )
    if re.search(
        r"\b(?:TODO|TBD|XX\.X)\b|\?\?|\{\{(?:metric|table):", text, re.IGNORECASE
    ):
        findings.append(("placeholder", "Unresolved placeholder or live binding."))
    # Ignore literal code before scanning math delimiters.
    prose = _outside_code(text)
    opened = ""
    start = 0
    for m in re.finditer(r"(?<!\\)(?:\$\$|\$)", prose):
        if not opened:
            opened, start = m[0], m.end()
        elif opened != m[0]:
            break
        else:
            if opened == "$" and re.search(r"(?<!\\)_", prose[start : m.start()]):
                findings.append(
                    ("math_underscore", "Preview inline subscripts in MathJax.")
                )
            opened = ""
    if opened:
        findings.append(("math_delimiter", "Unbalanced inline or display math."))
    lines = prose.splitlines()

    def cells(line: str) -> list[str]:
        return re.split(r"(?<!\\)\|", line.strip().strip("|"))

    i = 0
    while i < len(lines):
        if not lines[i].strip().startswith("|"):
            i += 1
            continue
        block = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            block.append(cells(lines[i]))
            i += 1
        if (
            len(block) < 2
            or any(not re.fullmatch(r"\s*:?-{3,}:?\s*", c) for c in block[1])
            or any(len(row) != len(block[0]) for row in block)
        ):
            findings.append(("table", "Invalid table separator or column count."))
    return findings


EXTERNAL_LINK = re.compile(
    r"\b(?:(?:https?|ftp)://|www\.|mailto:)[^\s<>()]+"
    r"|(?:\]\(|\]:)\s*<?//[^\s<>()]+",
    re.IGNORECASE,
)


def has_external_link(text: str) -> bool:
    return EXTERNAL_LINK.search(text) is not None
