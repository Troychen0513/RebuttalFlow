import os
from collections.abc import Iterator
from pathlib import Path

from pydantic import ValidationError

from rebuttalflow.state.atomic_io import sync_directory
from rebuttalflow.state.errors import StateError, invalid_schema
from rebuttalflow.state.projection import StateEvent


def create_log(path: Path) -> None:
    with path.open("xb") as out:
        os.fsync(out.fileno())
    sync_directory(path.parent)


def append_event(path: Path, event: StateEvent) -> None:
    # No O_CREAT: losing the audit log must never silently start a new history.
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_APPEND), "ab") as out:
        out.write(event.model_dump_json().encode("utf-8") + b"\n")
        out.flush()
        os.fsync(out.fileno())


def corrupt(path: Path, line: int, reason: str) -> StateError:
    return StateError(
        "corrupt_log",
        f"{path}:{line}",
        reason,
        "Inspect the audit log and its backup manually; do not retry or truncate automatically.",
    )


def read_events(path: Path) -> Iterator[StateEvent]:
    seen: set[str] = set()
    try:
        source = path.open("rb")
    except FileNotFoundError as exc:
        raise StateError(
            "missing_log",
            str(path),
            "Audit history is missing",
            "Restore events.jsonl from backup; snapshots are not a substitute.",
        ) from exc
    with source:
        for line, raw in enumerate(source, 1):
            if not raw.endswith(b"\n"):
                raise corrupt(path, line, "Incomplete event line (missing newline)")
            try:
                event = StateEvent.model_validate_json(raw)
            except ValidationError as exc:
                raise corrupt(path, line, invalid_schema(exc, "event").reason) from exc
            # Persisted envelopes must include their schema version explicitly.
            if set(StateEvent.model_fields) != event.model_fields_set:
                raise corrupt(path, line, "Missing persisted event fields")
            if event.event_id in seen:
                raise corrupt(path, line, f"duplicate event_id: {event.event_id}")
            seen.add(event.event_id)
            yield event
