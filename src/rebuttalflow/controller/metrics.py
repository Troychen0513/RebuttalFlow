import csv
import hashlib
import io
import json
import math
import re
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from rebuttalflow.controller.project import Changes, Project, Projection
from rebuttalflow.models.metric import Direction, MetricCard, Value
from rebuttalflow.models.response import LockedSpan, ResponseDraft
from rebuttalflow.state.impact import affected

Renderer = Callable[[str, dict[str, MetricCard]], tuple[str, list[str], int]]


def binding_impact(state: Projection, metric_id: str) -> dict[str, str | list[str]]:
    card = state.metrics.get(metric_id)
    if card is None:
        raise ValueError(f"Unknown metric: {metric_id}")
    return {
        "metric_id": metric_id,
        "source_path": card.source_path,
        "linked_issue_ids": sorted(card.linked_issue_ids),
        "bound_drafts": affected(state.drafts, metric_id),
    }


def number(s: str) -> Value:
    try:
        n = float(s)
        if not math.isfinite(n):
            raise ValueError
        return int(s) if re.fullmatch(r"[+-]?\d+", s) else n
    except ValueError:
        return s


def table(rows: list[dict[str, Value]], columns: list[str]) -> str:
    def line(values: list[Value]) -> str:
        return (
            "|"
            + "|".join(
                str(x).replace("|", r"\|").replace("\n", " ").replace("\r", " ")
                for x in values
            )
            + "|"
        )

    return "\n".join(
        [
            line(list(columns)),
            line(["---"] * len(columns)),
            *(line([r[c] for c in columns]) for r in rows),
        ]
    )


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f"Duplicate JSON metric field: {key}")
        fields[key] = value
    return fields


def _finite_float(token: str) -> float:
    value = float(token)
    if not math.isfinite(value):
        raise ValueError(f"Non-finite JSON metric number: {token}")
    return value


def parse(
    raw: bytes, suffix: str
) -> tuple[list[dict[str, Value]], dict[str, Value], Direction | None]:
    rows: list[dict[str, Value]]
    scalars: dict[str, Value] = {}
    direction = None
    text = raw.decode("utf-8-sig")
    if suffix == ".csv":
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        columns = next(reader, [])
        if not all(columns) or len(set(columns)) != len(columns):
            raise ValueError("Invalid CSV header")
        try:
            rows = [
                {c: number(v) for c, v in zip(columns, row, strict=True)}
                for row in reader
                if row
            ]
        except csv.Error as exc:
            raise ValueError("Malformed CSV") from exc
    elif suffix == ".json":
        data = json.loads(
            text,
            object_pairs_hook=_unique_fields,
            parse_float=_finite_float,
            parse_constant=_finite_float,
        )
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")
        if "rows" in data or "scalars" in data:
            scalars = TypeAdapter(dict[str, Value]).validate_python(
                data.get("scalars", {}), strict=True
            )
            rows = TypeAdapter(list[dict[str, Value]]).validate_python(
                data.get("rows") or ([scalars] if scalars else []), strict=True
            )
            if "claim_direction" in data:
                direction = TypeAdapter(Direction).validate_python(
                    data["claim_direction"]
                )
        else:
            rows = [TypeAdapter(dict[str, Value]).validate_python(data, strict=True)]
    else:
        raise ValueError("Expected CSV or JSON")
    if not rows or not rows[0] or any(set(r) != set(rows[0]) for r in rows):
        raise ValueError("Empty or inconsistent metric rows")
    generated: dict[str, Value] = {}
    if len(rows) == 1:
        generated.update(rows[0])
    for row in rows:
        label, *rest = list(rows[0])
        for col in rest:
            k = re.sub(r"[^\w-]+", "_", f"{row[label]}_{col}").strip("_")
            if k in generated and len(rows) > 1:
                raise ValueError("Duplicate scalar alias: " + k)
            generated[k] = row[col]
    return rows, {**generated, **scalars}, direction


def drift(old: MetricCard, new: MetricCard) -> bool:
    if old.claim_direction != new.claim_direction:
        return True
    for key, a in old.scalars.items():
        b = new.scalars.get(key)
        if b is None:
            return True
        if a == b:
            continue
        # Text scalars often name a comparison condition or state which results exist.
        if isinstance(a, str) or isinstance(b, str):
            return True
        if a * b < 0 or abs(b - a) >= abs(a) * 0.05:
            return True
    return False


def refresh(
    p: Project,
    renderer: Renderer,
    binding: tuple[str, str, list[str], str | None, Direction, dict[str, Value] | None]
    | None = None,
) -> dict[str, Any]:
    report: dict[str, Any] = {"changes": {}, "updated_drafts": [], "warnings": []}

    def update(s: Projection) -> Changes:
        delta = Changes()
        if binding:
            key, path, links, title, claim, overrides = binding
            items = [(key, path, links, title or key, claim, overrides or {})]
        else:
            items = [
                (
                    m.metric_id,
                    m.source_path,
                    m.linked_issue_ids,
                    m.title,
                    m.claim_direction,
                    m.scalar_overrides,
                )
                for m in s.metrics.values()
            ]
        now = datetime.now(UTC)
        impacted: set[str] = set()
        source_counts = Counter(item[1] for item in items)
        snapshots: dict[str, tuple[Path, bytes, str]] = {}
        for key, path, links, title, claim, overrides_dict in items:
            if set(links) - s.issues.keys():
                raise ValueError("Unknown linked issue")
            if path in snapshots:
                source, raw, digest = snapshots[path]
            else:
                source = p.source(path)
                raw = source.read_bytes()
                digest = hashlib.sha256(raw).hexdigest()
                if source_counts[path] > 1:
                    snapshots[path] = source, raw, digest
            source_counts[path] -= 1
            if not source_counts[path]:
                snapshots.pop(path, None)
            old = s.metrics.get(key)
            # Earlier binds could persist the source value over an explicit override.
            if (
                old
                and not binding
                and old.source_sha256 == digest
                and all(
                    old.scalars.get(k) == v and type(old.scalars.get(k)) is type(v)
                    for k, v in overrides_dict.items()
                )
            ):
                continue
            rows, scalars, source_direction = parse(raw, source.suffix.lower())
            m = MetricCard(
                metric_id=key,
                title=title or key,
                source_path=str(source.relative_to(p.workspace.project_dir)),
                source_sha256=digest,
                linked_issue_ids=links,
                columns=list(rows[0]),
                rows=rows,
                scalars={**scalars, **overrides_dict},
                scalar_overrides=overrides_dict,
                previous_scalars=old.scalars if old else {},
                claim_direction=source_direction or claim,
                previous_direction=old.claim_direction if old else None,
                markdown_table=table(rows, list(rows[0])),
                updated_at=now,
            )
            delta.metrics[key] = m
            before = old.scalars if old else {}
            report["changes"][key] = {
                k: [before.get(k), m.scalars.get(k)]
                for k in sorted(before.keys() | m.scalars.keys())
                if before.get(k) != m.scalars.get(k)
            }
            if old and drift(old, m):
                report["warnings"].append("direction_changed:" + key)
            impacted.update(affected(s.drafts, key))
            for issue_id in set(links) | set(old.linked_issue_ids if old else []):
                i = delta.issues.get(issue_id) or s.issues[issue_id]
                linked = set(i.metric_ids)
                if issue_id in links:
                    linked.add(key)
                else:
                    linked.discard(key)
                delta.issues[issue_id] = i.model_copy(
                    update={"metric_ids": sorted(linked)}
                )
        for target in sorted(impacted):
            d = s.drafts[target]
            text, ids, n = renderer(d.template_text, s.metrics | delta.metrics)
            reasons = sorted(
                set(d.stale_reasons)
                | {w for w in report["warnings"] if w.split(":", 1)[1] in ids}
            )
            delta.drafts[target] = d.model_copy(
                update={
                    "rendered_text": text,
                    "char_count": n,
                    "bound_metric_ids": ids,
                    "stale_reasons": reasons,
                    "version": d.version + 1,
                    "updated_at": now,
                }
            )
            report["updated_drafts"].append(target)
        return delta

    p.transact("bind_metric" if binding else "sync_metrics", update)
    return report


def save(
    p: Project,
    renderer: Renderer,
    target: str,
    template: str,
    issues: list[str] | None,
    spans: list[LockedSpan] | None,
    expected_version: int | None = None,
) -> ResponseDraft:
    cfg = p.config()

    def update(s: Projection) -> Changes:
        if target != "common" and (
            not s.review or not any(r.reviewer_id == target for r in s.review.reviewers)
        ):
            raise ValueError("Unknown draft target")
        old = s.drafts.get(target)
        if expected_version is not None and (
            not old or old.version != expected_version
        ):
            raise ValueError("Draft changed; request a fresh suggestion")
        links = issues if issues is not None else old.issue_ids if old else []
        if any(
            k not in s.issues or target not in {"common", s.issues[k].reviewer_id}
            for k in links
        ):
            raise ValueError("Issue does not belong to target")
        text, ids, n = renderer(template, s.metrics)
        d = ResponseDraft(
            target=target,
            issue_ids=links,
            template_text=template,
            rendered_text=text,
            bound_metric_ids=ids,
            reviewed_followups=[
                n.note_id for n in s.followups.values() if n.reviewer_id == target
            ],
            char_count=n,
            char_limit=cfg.common_char_limit if target == "common" else cfg.char_limit,
            locked_spans=spans
            if spans is not None
            else old.locked_spans
            if old
            else [],
            version=old.version + 1 if old else 1,
            updated_at=datetime.now(UTC),
        )
        return Changes(drafts={target: d})

    return p.transact("save_draft", update).drafts[target]
