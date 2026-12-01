import re

from rebuttalflow.controller.responses import AuditInput
from rebuttalflow.models.audit import Finding

NUMBER = re.compile(
    r"\b(Table|Tab|Figure|Fig|Section|Sec|Equation|Eq)\.?\s*[~(]?\s*([0-9]+(?:\.[0-9]+)*[a-z]?|[A-Z](?:\.[0-9]+)+)\b",
    re.IGNORECASE,
)
KEY = re.compile(r"\\(?:auto|eq|page|c|C)?ref\{([^{}]+)\}")
TYPED_KEY = re.compile(
    r"\b(table|tab|figure|fig|section|sec|equation|eq)\.?\s*~?\s*\\(?:auto|eq)?ref\{([^{}]+)\}",
    re.IGNORECASE,
)
KINDS = {"fig": "figure", "sec": "section", "eq": "equation", "tab": "table"}
EMPIRICAL = re.compile(
    r"\b(outperforms?|experiments? (?:shows?|demonstrates?)|(?:improves?|reduces?|increases?) (?:by |from )?\d)",
    re.IGNORECASE,
)


def consistency(b: AuditInput) -> list[Finding]:
    if not (b.strict_research or b.require_claim_checks):
        return []
    result = []

    def fail(rule: str, target: str, msg: str) -> None:
        result.append(Finding(rule=rule, level="FAIL", target=target, message=msg))

    build = b.build
    if b.requires_build and (
        not build or not build.succeeded or not b.pdf_intact or build.diagnostics
    ):
        fail(
            "latex_build_linter",
            "paper",
            "Compile a clean paper with a current PDF and no unresolved references/citations.",
        )
    index = build.aux_labels_index if build else {}
    numbers = {(x.kind, x.number) for x in index.values()}
    for d in b.drafts:
        if b.response_only and not build and (d.pdf_hash or d.paper_edit_locations):
            fail(
                "version_sync_linter",
                d.block_id,
                "A text-only response without a build cannot bind a PDF or report completed paper edits.",
            )
        if b.requires_build and (
            not build or not build.pdf_sha256 or d.pdf_hash != build.pdf_sha256
        ):
            fail(
                "version_sync_linter",
                d.block_id,
                "Bind the response to the current compiled PDF hash.",
            )
        text = b.files.get(d.block_id) or ""
        refs = "\n".join([text, *d.paper_edit_locations])
        for keys in KEY.findall(refs) if not b.lightweight_paper else []:
            for key in keys.split(","):
                if key.strip() not in index:
                    fail(
                        "latex_ref_linter", d.block_id, "Missing compiled label: " + key
                    )
        for kind, num in NUMBER.findall(refs) if not b.lightweight_paper else []:
            kind = KINDS.get(kind.lower(), kind.lower())
            if (kind, num) not in numbers:
                fail("latex_ref_linter", d.block_id, f"No compiled {kind} {num}.")
        typed = [
            *TYPED_KEY.findall(refs),
            *(("equation", k) for k in re.findall(r"\\eqref\{([^{}]+)\}", refs)),
        ]
        for kind, key in typed:
            if key in index and index[key].kind != KINDS.get(
                kind.lower(), kind.lower()
            ):
                fail("latex_ref_linter", d.block_id, f"{key} is not a compiled {kind}.")
        empirical = {
            k for k in d.issue_ids if k in b.issues and b.issues[k].route == "empirical"
        }
        covered: set[str] = set()
        citations = set(d.evidence_ids) | set(re.findall(r"\bE[0-9]{3,}\b", text))
        for cid in set(d.claim_ids) | set(re.findall(r"\bC[0-9]{3,}\b", text)):
            claim = b.claims.get(cid)
            ids = (
                set(claim.supporting_evidence_ids + claim.contradicting_evidence_ids)
                if claim
                else set()
            )
            if (
                not claim
                or not claim.confirmed_by
                or not ids
                or not ids <= citations
                or any(
                    k not in b.evidence
                    or b.evidence[k].validation_status != "validated"
                    or not b.evidence[k].human_verified
                    for k in ids
                )
            ):
                fail(
                    "evidence_ref_linter",
                    d.block_id,
                    f"{cid}: confirm the mapping and cite its validated supporting and contradicting evidence.",
                )
            else:
                covered.update(k for eid in ids for k in b.evidence[eid].issue_ids)
        disclosed = bool(
            d.no_evidence_reason and d.no_evidence_reason.casefold() in text.casefold()
        )
        if (empirical - covered and not disclosed) or (
            EMPIRICAL.search(text) and covered.isdisjoint(d.issue_ids)
        ):
            fail(
                "evidence_ref_linter",
                d.block_id,
                "Empirical assertion lacks a confirmed Claim-Evidence mapping; explicitly disclose missing evidence instead.",
            )
    return result
