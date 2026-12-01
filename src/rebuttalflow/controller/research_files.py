import json

from rebuttalflow.controller.experiment_files import write
from rebuttalflow.state.research import ResearchState
from rebuttalflow.state.workspace import Workspace


def research_files(ws: Workspace, s: ResearchState) -> None:
    if s.evidence:
        write(
            ws,
            "evidence/index.json",
            json.dumps(
                {
                    k: {
                        "task_id": e.task_id,
                        **(
                            {"provenance_kind": e.provenance_kind}
                            if e.external_source
                            else {}
                        ),
                        "status": e.validation_status,
                        "version": e.version,
                    }
                    for k, e in s.evidence.items()
                },
                indent=2,
            )
            + "\n",
        )
    for key, e in s.evidence.items():
        root = f"evidence/{key}"
        write(ws, root + "/evidence.json", e.model_dump_json(indent=2) + "\n")
        write(ws, root + "/interpretation.md", e.interpretation)
        for suffix, content in [("md", e.markdown_table), ("tex", e.latex_table)]:
            for folder in (root + "/tables", "results/tables"):
                write(ws, f"{folder}/{key}.{suffix}", content)
    if s.claims:
        write(
            ws,
            "claims/claims.json",
            json.dumps(
                {k: c.model_dump(mode="json") for k, c in s.claims.items()}, indent=2
            )
            + "\n",
        )
        lines = ["# Claim map", ""]
        for c in s.claims.values():
            lines.extend(
                [
                    f"## {c.claim_id}: {c.statement}",
                    f"Supports: {', '.join(c.supporting_evidence_ids) or 'none'}",
                    f"Contradicts / limits: {', '.join(c.contradicting_evidence_ids) or 'none'}",
                    f"Mapping confirmed by: {c.confirmed_by or 'not confirmed'}",
                    "",
                ]
            )
        write(ws, "claims/claim_map.md", "\n".join(lines))
    for b in s.builds:
        write(
            ws, f"paper/{b.build_id}/manifest.json", b.model_dump_json(indent=2) + "\n"
        )
