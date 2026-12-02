import base64
import hashlib
import re
from html import escape
from html.parser import HTMLParser
from importlib.resources import files
from pathlib import Path
from secrets import token_hex

from markdown_it import MarkdownIt
from mdit_py_plugins.dollarmath import dollarmath_plugin

from rebuttalflow.controller.project import Project
from rebuttalflow.models.metric import MetricCard
from rebuttalflow.models.response import ResponseDraft
from rebuttalflow.outer_loop.drafting.render import TOKEN, render

MARKDOWN = (
    MarkdownIt("commonmark", {"html": False})
    .enable("table")
    .disable(["image", "link", "autolink"])
    .use(
        dollarmath_plugin,
        allow_labels=False,
        double_inline=True,
        renderer=lambda tex, opts: (
            f'<span class="rf-math" data-mode="{"block" if opts["display_mode"] else "inline"}">{escape(tex)}</span>'
        ),
    )
)


def preview(text: str) -> str:
    return str(MARKDOWN.render(text))


def metric_preview(
    d: ResponseDraft, metrics: dict[str, MetricCard], *, shared: bool = False
) -> str:
    # Opaque markers pass through safe Markdown; raw prose cannot forge them.
    prefix = "RF" + token_hex(16)
    replacements: list[tuple[str, str]] = []

    def token(m: re.Match[str]) -> str:
        key = m["table"] or m["metric"]
        card = metrics.get(key)
        output = render(m[0], metrics)[0]
        if not card:
            return output
        changes = ", ".join(
            f"{k}: {old} → {card.scalars.get(k, 'missing')}"
            for k, old in card.previous_scalars.items()
            if card.scalars.get(k) != old
        )
        title = escape(
            " · ".join(
                filter(
                    None, [card.source_path, changes, ", ".join(card.linked_issue_ids)]
                )
            ),
            quote=True,
        )
        marker = prefix + str(len(replacements)) + "X"
        if shared:
            title = "Bound result: " + escape(key)
        if m["table"]:
            html = preview(output).replace(
                "<table>", f'<table class="live-table" title="{title}">', 1
            )
            replacements.append(("<p>" + marker + "</p>", html))
            return "\n\n" + marker + "\n\n"
        replacements.append(
            (
                marker,
                f'<mark class="live-number" title="{title}">{escape(output)}</mark>',
            )
        )
        return marker

    html = preview(TOKEN.sub(token, d.template_text))
    for marker, content in replacements:
        html = html.replace(marker, content)
    return html


def visible_text(text: str) -> str:
    pieces: list[str] = []

    class Reader(HTMLParser):
        def handle_data(self, data: str) -> None:
            pieces.append(data)

    Reader().feed(preview(text))
    return "".join(pieces)


def review_key(p: Project) -> str:
    return (
        hashlib.sha256(
            (p.workspace.root / "reviews/raw_snapshot.json").read_bytes()
        ).hexdigest()
        if p.read().review
        else "no-reviews"
    )


def share(p: Project, out: Path) -> None:
    s = p.read()
    if (
        out.resolve().is_relative_to(p.workspace.root)
        or out.resolve() != out.absolute()
    ):
        raise ValueError("Choose a new HTML file outside .rebuttal")
    reviews = (
        {r.reviewer_id: r.raw_text for r in s.review.reviewers} if s.review else {}
    )
    sections = []
    links = []
    for k in dict.fromkeys(["common", *reviews, *s.drafts]):
        d = s.drafts.get(k)
        if not d and k not in reviews:
            continue
        embedded = (
            {m["table"] for m in TOKEN.finditer(d.template_text) if m["table"]}
            if d
            else set()
        )
        tables = (
            "".join(
                preview(s.metrics[m].markdown_table)
                for m in d.bound_metric_ids
                if m in s.metrics and m not in embedded
            )
            if d
            else ""
        )
        name = "Common" if k == "common" else k
        links.append(f'<a href="#review-{k}">{name}</a>')
        discussion = "".join(
            f"<h3>Follow-up</h3>{preview(f.raw_text)}"
            for f in s.followups.values()
            if f.reviewer_id == k
        )
        original = (
            preview(reviews[k]) if k in reviews else "<p>Shared across reviewers.</p>"
        )
        sections.append(
            f'<section id="review-{k}" data-target="{k}"><div class="section-title"><h2>{name}</h2></div><div class="pair"><aside><h3>Reviewer</h3><div class="passage original">{original}{discussion}</div></aside><article><h3>Response · {d.char_count if d else 0:,} characters</h3><div class="passage">{metric_preview(d, s.metrics, shared=True) if d else "<p>No draft yet.</p>"}{tables}</div></article></div></section>'
        )
    assets = files("rebuttalflow.outer_loop.drafting").joinpath("assets")
    scripts = [
        assets.joinpath(n).read_text() for n in ("katex.min.js", "math.js", "pack.js")
    ]
    license_text = assets.joinpath("KaTeX-LICENSE.txt").read_text()
    # Hash exactly the inline bytes seen by the browser. No review data goes into scripts.
    scripts[0] = "/* " + license_text + " */\n" + scripts[0]
    style = assets.joinpath("pack.css").read_text()

    def digest(body: str) -> str:
        return (
            "'sha256-"
            + base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
            + "'"
        )

    csp = f"default-src 'none'; script-src {' '.join(map(digest, scripts))}; style-src {digest(style)}; base-uri 'none'; form-action 'none'; connect-src 'none'"
    cfg = p.config()
    with out.open("x", encoding="utf-8") as f:
        f.write(f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="{csp}"><title>{escape(cfg.project_name)} · Rebuttal review</title><style>{style}</style></head>
<body data-workspace="{review_key(p)}"><header><div class="brand"><b>R</b> RebuttalFlow</div><button id="download" disabled>Export comments JSON</button></header>
<div class="topline"><p>{escape(cfg.venue.upper())} / AUTHOR RESPONSE</p><h1>{escape(cfg.project_name)}</h1></div>
<main><div><nav aria-label="Responses">{"".join(links)}</nav>{"".join(sections)}</div>
<aside class="rail"><h2>Margin notes</h2><p class="eyebrow" id="where">Selected passage</p><blockquote id="quote">No passage selected</blockquote><label>Author<input id="author" value="Advisor"></label><label>Comment<textarea id="note" rows="3"></textarea></label><button id="add" disabled>Add comment</button><h3>Annotations · <span id="total">0</span></h3><ol id="list"></ol></aside></main>
{"".join("<script>" + script + "</script>" for script in scripts)}</body></html>''')
