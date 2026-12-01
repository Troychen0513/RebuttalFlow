from rebuttalflow.models.response import ResponseDraft


def stale(drafts: dict[str, ResponseDraft]) -> dict[str, list[str]]:
    return {k: d.stale_reasons for k, d in drafts.items() if d.stale_reasons}
