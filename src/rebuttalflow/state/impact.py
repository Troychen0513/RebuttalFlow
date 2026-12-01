from rebuttalflow.models.response import ResponseDraft


def affected(drafts: dict[str, ResponseDraft], metric_id: str) -> list[str]:
    return sorted(k for k, d in drafts.items() if metric_id in d.bound_metric_ids)
