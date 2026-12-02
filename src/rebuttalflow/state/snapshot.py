import json
from collections.abc import Callable, Iterator
from typing import Any

from rebuttalflow.state.atomic_io import atomic_write
from rebuttalflow.state.event_log import corrupt, read_events
from rebuttalflow.state.projection import Projection, StateEvent
from rebuttalflow.state.workspace import Workspace


def replay(
    ws: Workspace, *, on_event: Callable[[StateEvent], None] | None = None
) -> Projection:
    state = Projection()
    for n, event in enumerate(read_events(ws.log), 1):
        try:
            state.apply(event)
        except ValueError as exc:
            raise corrupt(ws.log, n, str(exc)) from exc
        if on_event is not None:
            on_event(event)
    if not state.event_count:
        raise corrupt(ws.log, 1, "Missing init event")
    return state


def artifacts(state: Projection) -> Iterator[tuple[str, str]]:
    yield "state/snapshot.json", state.model_dump_json(indent=2) + "\n"
    if state.review:
        # Existing packs bind to the exact pre-upgrade snapshot bytes.
        exclude: dict[str, Any] = {}
        if "scales" not in state.review.model_fields_set:
            exclude = {
                "scales": True,
                "forum_id": True,
                "reviewers": {
                    "__all__": {"raw_rating", "raw_confidence", "source_note_id"}
                },
            }
        yield (
            "reviews/raw_snapshot.json",
            state.review.model_dump_json(indent=2, exclude=exclude) + "\n",
        )
    if state.followups:
        yield (
            "reviews/followups.json",
            json.dumps(
                [n.model_dump(mode="json") for n in state.followups.values()],
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
        )
    for key, ref in state.refs.items():
        title = ref.canonical_title or ref.query_title
        quotes = [
            i.original_quote for i in state.issues.values() if i.id in ref.mentioned_by
        ]
        if state.review:
            quotes.extend(
                line
                for r in state.review.reviewers
                if r.reviewer_id in ref.mentioned_by
                for line in r.raw_text.splitlines()
                if ref.query_title.casefold() in line.casefold()
            )
        yield (
            f"refs/{key}.md",
            "\n".join(
                [
                    f"# {key}: {title}",
                    f"Status: {ref.fetch_status}; contemporaneous: {ref.is_contemporaneous}",
                    ref.url or "",
                    ref.abstract or "",
                    f"Code: {ref.repo_url or 'not confirmed'}",
                    f"Metrics: {ref.key_metrics_note or '-'}",
                    f"Differentiation: {ref.differentiation_note or '-'}",
                    "Quoted review data:",
                    *("> " + q for q in quotes),
                    "BibTeX:",
                    "```bibtex",
                    f"@misc{{{key}, title={{{title}}}, author={{{' and '.join(ref.authors)}}}, year={{{ref.year or ''}}}}}",
                    "```",
                    "",
                ]
            ),
        )
    for key, metric in state.metrics.items():
        yield f"metrics/{key}.json", metric.model_dump_json(indent=2) + "\n"
    for target, draft in state.drafts.items():
        yield f"drafts/{target}.tmpl.md", draft.template_text
        yield f"drafts/{target}.rendered.md", draft.rendered_text
    yield (
        "feedback/queue.json",
        json.dumps(
            [
                a.model_dump(mode="json")
                for a in state.comments.values()
                if a.author == "Author" and a.status == "open"
            ],
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
    )
    for name, records in (
        ("refs/index", state.refs),
        ("feedback/comments", state.comments),
        ("feedback/redteam", state.redteam),
    ):
        yield (
            name + ".json",
            json.dumps(
                [r.model_dump(mode="json") for r in records.values()],
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
        )


def materialize(ws: Workspace, state: Projection) -> None:
    for name, text in artifacts(state):
        path = ws.root / name
        if path.resolve() != path:
            raise ValueError("Symlinked workspace artifact")
        path.parent.mkdir(exist_ok=True)
        if not path.exists() or path.read_bytes() != text.encode():
            atomic_write(path, text)
    for tmp in ws.state.glob("*.tmp"):
        tmp.unlink()
