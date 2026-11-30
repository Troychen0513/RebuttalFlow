"""Read-only numerical checks on verbatim excerpts of a local draft."""

import hashlib
import operator
import re
from collections import Counter
from collections.abc import Hashable
from decimal import Decimal, InvalidOperation
from html import escape
from pathlib import Path
from typing import TypeVar

import yaml
from pydantic import BaseModel
from yaml.constructor import ConstructorError
from yaml.nodes import MappingNode, ScalarNode

from rebuttalflow.controller.project import StateError
from rebuttalflow.models.response_evidence import (
    AnnotatedDraft,
    CheckRow,
    ClaimRow,
    EvidenceAuditReport,
    EvidenceCheck,
    ExistingResults,
    ResultTable,
    ReviewExcerpts,
    ReviewRow,
    Verdict,
)

M = TypeVar("M", bound=BaseModel)
OPERATORS = {
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
    ">=": operator.ge,
    ">": operator.gt,
}
LIMITS = (
    "Checks only annotated claims against imported numbers. Human review is still "
    "required for claim wording, review coverage, source validity and comparability. "
    "This report does not validate experiments or authorize submission."
)


class AuditLoader(yaml.SafeLoader):
    def construct_mapping(
        self, node: MappingNode, deep: bool = False
    ) -> dict[Hashable, object]:
        # Overwriting a repeated result cell can silently hide contrary evidence.
        pairs = self.construct_pairs(node, deep=deep)
        mapping: dict[Hashable, object] = {}
        for key, value in pairs:
            if not isinstance(key, str) or key in mapping:
                raise ConstructorError(
                    None, None, "Duplicate or non-string mapping key", node.start_mark
                )
            mapping[key] = value
        return mapping


def _decimal(loader: AuditLoader, node: ScalarNode) -> Decimal:
    try:
        return Decimal(loader.construct_scalar(node).replace("_", ""))
    except InvalidOperation as exc:
        raise ConstructorError(None, None, "Invalid decimal", node.start_mark) from exc


AuditLoader.add_constructor("tag:yaml.org,2002:float", _decimal)


def _input_error(entity: str, reason: str) -> StateError:
    return StateError(
        "invalid_audit_input", entity, reason, "Correct the audit input and retry.", 2
    )


def _load(path: Path, schema: type[M], fingerprints: dict[str, str], role: str) -> M:
    raw = path.read_bytes()
    try:
        data = yaml.load(raw.decode("utf-8"), Loader=AuditLoader)
    except (UnicodeError, yaml.YAMLError) as exc:
        raise _input_error(
            role, "Expected UTF-8 YAML/JSON with unique string keys and valid decimals."
        ) from exc
    fingerprints[role] = hashlib.sha256(raw).hexdigest()
    return schema.model_validate(data)


def _unique(ids: list[str], entity: str) -> None:
    if len(ids) != len(set(ids)):
        raise _input_error(entity, "IDs must be unique.")


def _evaluate(check: EvidenceCheck, table: ResultTable | None) -> list[CheckRow]:
    if table is None:
        return [
            CheckRow(
                check=check,
                condition=check.condition,
                verdict="insufficient",
                reason=f"Result {check.result} was not imported.",
            )
        ]
    rows = []
    for condition in [check.condition] if check.condition else sorted(table.conditions):
        cells = table.conditions.get(condition, {})
        observed = cells.get(check.method)
        reference = cells.get(check.baseline) if check.baseline else check.value
        verdict: Verdict
        reason = None
        if condition not in table.conditions:
            verdict = "insufficient"
            reason = "Condition not in the imported result."
        elif observed is None or reference is None:
            verdict = "insufficient"
            missing = check.method if observed is None else check.baseline
            reason = f"Missing measurement: {missing}."
        else:
            verdict = (
                "supported"
                if OPERATORS[check.op](observed, reference)
                else "contradicted"
            )
        rows.append(
            CheckRow(
                check=check,
                condition=condition,
                source=table.source,
                scope=table.scope,
                metric=table.metric,
                unit=table.unit,
                observed=observed,
                reference=reference,
                verdict=verdict,
                reason=reason,
            )
        )
    return rows


def audit_existing(reviews: Path, results: Path, draft: Path) -> EvidenceAuditReport:
    input_sha256: dict[str, str] = {}
    excerpts = _load(reviews, ReviewExcerpts, input_sha256, "reviews").reviews
    tables = _load(results, ExistingResults, input_sha256, "results").results
    annotated = _load(draft, AnnotatedDraft, input_sha256, "draft")
    _unique([r.id for r in excerpts], "reviews")
    _unique([t.id for t in tables], "results")
    _unique([c.id for c in annotated.claims], "draft")
    by_result = {t.id: t for t in tables}
    linked: dict[str, list[str]] = {r.id: [] for r in excerpts}
    claims: list[ClaimRow] = []
    for claim in annotated.claims:
        if claim.quote not in annotated.text:
            raise _input_error(claim.id, "Quote must occur verbatim in the draft text.")
        _unique(claim.review_ids, claim.id)
        for review_id in claim.review_ids:
            if review_id not in linked:
                raise _input_error(claim.id, f"Unknown review excerpt ID: {review_id}.")
            linked[review_id].append(claim.id)
        checks = [
            row
            for check in claim.checks
            for row in _evaluate(check, by_result.get(check.result))
        ]
        outcomes = {row.verdict for row in checks}
        verdict: Verdict = (
            "contradicted"
            if "contradicted" in outcomes
            else "supported"
            if outcomes == {"supported"}
            else "insufficient"
        )
        claims.append(
            ClaimRow(
                id=claim.id,
                quote=claim.quote,
                review_ids=claim.review_ids,
                verdict=verdict,
                checks=checks,
            )
        )
    return EvidenceAuditReport(
        passed=all(c.verdict == "supported" for c in claims) and all(linked.values()),
        limitations=LIMITS,
        input_sha256=input_sha256,
        claims=claims,
        reviews=[ReviewRow(**r.model_dump(), claim_ids=linked[r.id]) for r in excerpts],
    )


def _cell(text: str) -> str:
    text = escape(" ".join(text.splitlines()), quote=False)
    return re.sub(r"([\\|`*\[\]~])", r"\\\1", text)


def _row(*cells: str) -> str:
    return "| " + " | ".join(map(_cell, cells)) + " |"


def _observed(row: CheckRow) -> str:
    def value(number: Decimal | None) -> str:
        return "missing" if number is None else f"{number} {row.unit or ''}".rstrip()

    return f"{value(row.observed)} vs {value(row.reference)}"


def render_evidence_audit(report: EvidenceAuditReport) -> str:
    rows = [
        "# Reply evidence audit",
        "",
        report.limitations,
        "",
        "Status: " + ("checks passed" if report.passed else "review required"),
        "",
        "| Claim | Review | Verdict | Checks |",
        "| --- | --- | --- | --- |",
    ]
    for claim in report.claims:
        counts = Counter(check.verdict for check in claim.checks)
        detail = ", ".join(
            f"{count} {status}" for status, count in sorted(counts.items())
        )
        rows.append(
            _row(
                f"{claim.id}: {claim.quote}",
                ", ".join(claim.review_ids),
                claim.verdict,
                detail or "No numerical checks specified.",
            )
        )
    rows.extend(
        [
            "",
            "## Numerical checks",
            "",
            "| Claim | Result | Condition | Comparison | Observed | Verdict |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    sources: dict[str, CheckRow] = {}
    for claim in report.claims:
        for check in claim.checks:
            target = check.check
            if check.source:
                sources[target.result] = check
            reference = target.baseline or str(target.value)
            verdict = (
                f"{check.verdict}: {check.reason}" if check.reason else check.verdict
            )
            rows.append(
                _row(
                    claim.id,
                    target.result,
                    check.condition or "-",
                    f"{target.method} {target.op} {reference}",
                    _observed(check),
                    verdict,
                )
            )
    if sources:
        rows.extend(
            [
                "",
                "## Result sources",
                "",
                "| Result | Metric | Scope | Source |",
                "| --- | --- | --- | --- |",
            ]
        )
        for key, source in sources.items():
            rows.append(
                _row(
                    key,
                    f"{source.metric} ({source.unit})",
                    source.scope or "",
                    source.source or "",
                )
            )
    rows.extend(
        [
            "",
            "## Review excerpt links",
            "",
            "| Review | Original excerpt | Source | Linked claims |",
            "| --- | --- | --- | --- |",
        ]
    )
    for r in report.reviews:
        rows.append(
            _row(
                r.id, r.excerpt, r.source or "-", ", ".join(r.claim_ids) or "Not linked"
            )
        )
    rows.extend(["", "## Input SHA-256", ""])
    rows.extend(f"- {role}: `{digest}`" for role, digest in report.input_sha256.items())
    return "\n".join(rows)
