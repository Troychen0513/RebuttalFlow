import json
from collections.abc import Iterator

from rebuttalflow.state.atomic_io import atomic_write
from rebuttalflow.state.event_log import corrupt, read_events
from rebuttalflow.state.projection import Projection
from rebuttalflow.state.workspace import Workspace


def replay(ws: Workspace) -> Projection:
    state = Projection()
    for n, event in enumerate(read_events(ws.log), 1):
        try:
            state.apply(event)
        except ValueError as exc:
            raise corrupt(ws.log, n, str(exc)) from exc
    if not state.event_count:
        raise corrupt(ws.log, 1, "Missing init event")
    return state


def artifacts(state: Projection) -> Iterator[tuple[str, str]]:
    yield "state/snapshot.json", state.model_dump_json(indent=2) + "\n"
    if state.review:
        yield "reviews/raw_snapshot.json", state.review.model_dump_json(indent=2) + "\n"
    for key, metric in state.metrics.items():
        yield f"metrics/{key}.json", metric.model_dump_json(indent=2) + "\n"
    for target, draft in state.drafts.items():
        yield f"drafts/{target}.tmpl.md", draft.template_text
        yield f"drafts/{target}.rendered.md", draft.rendered_text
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
        if not path.exists() or path.read_bytes() != text.encode():
            atomic_write(path, text)
    for tmp in ws.state.glob("*.tmp"):
        tmp.unlink()
