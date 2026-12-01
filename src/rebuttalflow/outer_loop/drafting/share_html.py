import hashlib
import re
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from secrets import token_hex

from markdown_it import MarkdownIt

from rebuttalflow.controller.project import Project
from rebuttalflow.models.metric import MetricCard
from rebuttalflow.models.response import ResponseDraft
from rebuttalflow.models.review import ReviewSnapshot
from rebuttalflow.outer_loop.drafting.render import TOKEN, render

MARKDOWN = (
    MarkdownIt("commonmark", {"html": False})
    .enable("table")
    .disable(["image", "link", "autolink"])
)


def preview(text: str) -> str:
    return str(MARKDOWN.render(text))


def metric_preview(d: ResponseDraft, metrics: dict[str, MetricCard]) -> str:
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


def _review_key(review: ReviewSnapshot | None) -> str:
    if review is None:
        return "no-reviews"
    # Match identifiers in packs created from the materialized review snapshot.
    content = review.model_dump_json(indent=2) + "\n"
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def review_key(p: Project) -> str:
    return _review_key(p.read().review)


def share(p: Project, out: Path, *, targets: list[str] | None = None) -> None:
    s = p.read()
    if (
        out.resolve().is_relative_to(p.workspace.root)
        or out.resolve() != out.absolute()
    ):
        raise ValueError("Choose a new HTML file outside .rebuttal")
    reviews = (
        {r.reviewer_id: r.raw_text for r in s.review.reviewers} if s.review else {}
    )
    selected = set(targets or ())
    if missing := selected - reviews.keys() - s.drafts.keys():
        raise ValueError("Unknown share target: " + ", ".join(sorted(missing)))
    sections = []
    for k in dict.fromkeys(["common", *reviews, *s.drafts]):
        if selected and k not in selected:
            continue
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
        heading = (
            f"Response v{d.version} · {d.char_count} characters"
            if d
            else "Response draft pending"
        )
        sections.append(
            f'<section data-target="{escape(k)}"><h2>{escape(k)}</h2><div class="pair"><aside><h3>Review</h3><pre>{escape(reviews.get(k, ""))}</pre></aside><article><h3>{heading}</h3>{preview(d.rendered_text) if d else ""}{tables}</article></div></section>'
        )
    with out.open("x", encoding="utf-8") as f:
        f.write(
            HTML.replace("PACK_KEY", _review_key(s.review)).replace(
                "PACK_SECTIONS", "".join(sections)
            )
        )


HTML = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><title>Rebuttal review pack</title>
<style>body{font:16px/1.55 system-ui;color:#202c35;margin:0 auto;max-width:1040px;padding:24px}header,.pair,footer{display:flex;gap:20px;flex-wrap:wrap}header,footer{align-items:center;justify-content:space-between}section{border-top:1px solid #aab4b9}.pair>*{flex:1 1 300px;min-width:0}pre{white-space:pre-wrap;font:inherit}td,th{border-bottom:1px solid #ccd8da;padding:4px}article{overflow:auto}button,textarea,input{font:inherit}textarea{width:100%}blockquote{border-left:3px solid #36866f;padding-left:12px}footer{position:sticky;bottom:0;background:white;padding:12px 0}</style>
<header><h1>Rebuttal review</h1><button id="download">Export comments JSON</button></header>PACK_SECTIONS
<h2>Advisor comments</h2><ol id="list"></ol><footer><label>Author <input id="author" value="Advisor"></label><output id="quote"></output><textarea id="note" aria-label="Comment"></textarea><button id="add" disabled>Add comment</button></footer>
<script>const qs=id=>document.getElementById(id),comments=[];let selection=null;
document.addEventListener("selectionchange",()=>{const s=getSelection(),node=s.anchorNode?.parentElement?.closest("section");if(node&&node.contains(s.focusNode)&&s.toString().trim()){selection={target:node.dataset.target,selected_text:s.toString()};qs("quote").textContent=selection.target+": "+selection.selected_text;qs("add").disabled=false;}});
qs("add").onclick=()=>{if(!selection||!qs("note").value.trim())return;const a={...selection,comment_id:"C"+crypto.randomUUID(),author:qs("author").value,instruction:qs("note").value,status:"open",created_at:new Date().toISOString()};comments.push(a);const li=document.createElement("li");li.textContent=a.target+" · "+a.selected_text+": "+a.instruction;qs("list").append(li);qs("note").value="";};
qs("download").onclick=()=>{const link=document.createElement("a");link.href=URL.createObjectURL(new Blob([JSON.stringify({workspace:"PACK_KEY",comments},null,2)],{type:"application/json"}));link.download="advisor-comments.json";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);};</script></html>"""
