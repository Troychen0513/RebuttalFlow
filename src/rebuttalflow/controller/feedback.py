from collections.abc import Callable
from typing import Any

from rebuttalflow.controller.project import Changes, Project, Projection
from rebuttalflow.models.feedback import AdvisorComment, RedTeamFinding


def _normalized(text: str) -> str:
    return " ".join(text.split())


def _anchor_status(state: Projection, visible: Callable[[str], str]) -> dict[str, str]:
    comments = [a for a in state.comments.values() if a.status == "open"]
    bodies = {
        key: _normalized(visible(state.drafts[key].rendered_text))
        for key in {a.target for a in comments} & state.drafts.keys()
    }
    statuses = {}
    for comment in comments:
        body = bodies.get(comment.target)
        if body is None:
            statuses[comment.comment_id] = "draft_missing"
            continue
        selection = _normalized(comment.selected_text)
        first = body.find(selection)
        if first == -1:
            status = "not_found"
        elif body.find(selection, first + 1) != -1:
            status = "multiple_matches"
        else:
            status = "present"
        statuses[comment.comment_id] = status
    return statuses


def manage(
    p: Project, action: str, data: dict[str, Any], visible: Callable[[str], str] = str
) -> dict[str, Any]:
    if action == "list":
        s = p.read()
        result: dict[str, Any] = {
            "comments": list(s.comments.values()),
            "redteam": list(s.redteam.values()),
        }
        if data.get("check_anchors") is True:
            result["anchors"] = _anchor_status(s, visible)
        return result

    def update(s: Projection) -> Changes:
        if action in {"import", "queue"}:
            delta = Changes()
            if not isinstance(data.get("comments"), list):
                raise ValueError("Expected comments array")
            for raw in data["comments"]:
                a = AdvisorComment.model_validate(raw)
                if (
                    not a.selected_text.strip()
                    or not a.instruction.strip()
                    or (
                        a.target not in s.drafts
                        and (
                            action == "queue"
                            or not s.review
                            or a.target
                            not in {r.reviewer_id for r in s.review.reviewers}
                        )
                    )
                ):
                    raise ValueError("Invalid comment or draft target")
                old = delta.comments.get(a.comment_id) or s.comments.get(a.comment_id)
                if old:
                    if old.model_dump(exclude={"status"}) != a.model_dump(
                        exclude={"status"}
                    ):
                        raise ValueError("Conflicting comment ID")
                    continue
                if a.status != "open":
                    raise ValueError("New comments must be open")
                if action == "queue" and _normalized(
                    a.selected_text
                ) not in _normalized(visible(s.drafts[a.target].rendered_text)):
                    raise ValueError("Selection is out of date")
                delta.comments[a.comment_id] = a
            return delta
        if action == "resolve":
            key = data.get("comment_id")
            status = data.get("status", "applied")
            if key not in s.comments or status not in {"applied", "dismissed"}:
                raise ValueError("Invalid comment resolution")
            if s.comments[key].status == status:
                return Changes()
            return Changes(
                comments={key: s.comments[key].model_copy(update={"status": status})}
            )
        if action == "record_redteam":
            findings: dict[str, RedTeamFinding] = {}
            reviewers = (
                {"reviewer:" + r.reviewer_id for r in s.review.reviewers}
                if s.review
                else set()
            )
            for raw in data.get("findings", []):
                f = RedTeamFinding.model_validate(raw)
                if (
                    not f.critique.strip()
                    or f.target not in s.drafts
                    or (
                        f.persona != "ac"
                        and (
                            f.persona not in reviewers
                            or f.target
                            not in {"common", f.persona.removeprefix("reviewer:")}
                        )
                    )
                ):
                    raise ValueError("Invalid blinded finding")
                previous = findings.get(f.finding_id) or s.redteam.get(f.finding_id)
                if previous:
                    if previous != f and not (
                        previous.resolved
                        and previous == f.model_copy(update={"resolved": True})
                    ):
                        raise ValueError("Conflicting finding ID")
                    continue
                findings[f.finding_id] = f
            return Changes(redteam=findings)
        if action == "resolve_redteam":
            key = data.get("finding_id")
            if key not in s.redteam:
                raise ValueError("Unknown finding")
            if s.redteam[key].resolved:
                return Changes()
            return Changes(
                redteam={key: s.redteam[key].model_copy(update={"resolved": True})}
            )
        raise ValueError("Unknown feedback operation")

    state = p.transact("feedback_" + action, update)
    return {
        "comments": list(state.comments.values()),
        "redteam": list(state.redteam.values()),
    }
