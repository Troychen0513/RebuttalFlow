"""Deterministic, offline checks. No paper build, network access or model inference."""

import re
from typing import Any, Literal
from urllib.parse import urlsplit

from rebuttalflow.controller.project import Project
from rebuttalflow.controller.responses import AuditInput, Responses
from rebuttalflow.models.audit import AuditReport, Finding
from rebuttalflow.outer_loop.linters.consistency import consistency

RuleLevel = Literal["PASS", "WARN", "FAIL"]
REMINDER = "Automated anonymity scanning does not replace human review."
RULES = (
    "char_limit_linter",
    "coverage_linter",
    "evidence_ref_linter",
    "basic_ref_linter",
    "anonymity_linter",
)
REF = re.compile(
    r"\?\?|\\(?:auto|eq)?ref\{\s*(?:\}|$)|\b(?:Table|Fig(?:ure)?|Sec(?:tion)?)\b\.?[ \t]*(?:\[\s*\]|\{\s*\}|TBD\b|X+\b|(?=[,;:!?]|$))",
    re.IGNORECASE | re.MULTILINE,
)
EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b", re.IGNORECASE)
URL = re.compile(r"(?:https?://|www\.|(?:github|gitlab)\.com/)\S+", re.IGNORECASE)
IDENTITY = re.compile(
    r"\b(?:our (?:university|institution|lab)\b|(?:university|institute) of\s+\w+|[A-Z][a-z]+ University\b|(?:authors?|affiliation)\s*:|acknowledg(?:e?ments?|ed)\b|we thank\b)",
    re.IGNORECASE,
)
REVIEWER_COURTESY = re.compile(
    r"(?i:we thank (?:all (?:the )?|the )?(?:anonymous )?"
    r"(?:reviewers|reviewer(?:\s+(?:#?[0-9]{1,4}|(?=[A-Za-z0-9]{1,8}\b)[A-Za-z0-9]*[0-9][A-Za-z0-9]*))?))"
    r"(?: for [a-z][a-z, '-]{0,200})?"
    r"(?=[.!?](?:\s|$)|\Z)"
)


def generic_reviewer_thanks(text: str, start: int) -> bool:
    match = REVIEWER_COURTESY.match(text, start)
    # A second recipient ("and ... for ...") is not an anonymous reviewer salutation.
    return bool(
        match
        and all(
            " for " not in clause
            for clause in re.split(r"(?:,\s*|\s+)and\s+", match[0])[1:]
        )
    )


def check(bundle: AuditInput) -> AuditReport:
    findings = consistency(bundle)
    # The existing PDF binding check already reports this exact stale dependency.
    pdf_failures = {
        f.target
        for f in findings
        if f.rule == "version_sync_linter" and f.level == "FAIL"
    }
    findings.extend(
        f
        for f in bundle.workspace_findings
        if not (f.rule == "manuscript_changed" and f.target in pdf_failures)
    )

    def add(rule: str, level: RuleLevel, target: str, message: str) -> None:
        findings.append(Finding(rule=rule, level=level, target=target, message=message))

    venue = bundle.venue
    covered, reviewers = set[str](), set[str]()
    if not bundle.drafts:
        add("coverage_linter", "FAIL", "drafts", "Register at least one response.")
    if venue.character_limit is None or not venue.verified_by_human:
        add(
            "char_limit_linter",
            "WARN",
            "venue",
            "Human verification of the venue rules is outstanding."
            if not venue.verified_by_human
            else "No character limit configured.",
        )
    for d in bundle.drafts:
        text = bundle.files[d.block_id]
        if text is None or text != d.text:
            add(
                "coverage_linter",
                "FAIL",
                d.draft_path,
                "Draft is missing or differs from its registered version; re-register it.",
            )
        text = text or ""
        if venue.character_limit is not None and len(text) > venue.character_limit:
            add(
                "char_limit_linter",
                "FAIL",
                d.block_id,
                f"{len(text)} characters exceeds limit {venue.character_limit}.",
            )
        for key in d.issue_ids:
            issue = bundle.issues.get(key)
            if (
                issue is None
                or not issue.human_confirmed
                or issue.response_block_id != d.block_id
                or issue.status
                not in {"drafted", "audited", "approved", "submitted", "closed"}
                or not issue.source_hash
                or issue.source_hash
                != bundle.archive.note_hashes.get(issue.source_note_id)
            ):
                add(
                    "coverage_linter",
                    "FAIL",
                    key,
                    "Mapping is no longer current and confirmed; recheck triage and register the draft.",
                )
            elif d.target_reviewer in {"general", issue.review_id}:
                covered.add(key)
                reviewers.add(issue.review_id)
                if issue.disposition in {
                    "limitation_acknowledged",
                    "partially_addressed",
                    "not_addressed",
                }:
                    disclosure = (
                        d.disposition_summary.get(key) or issue.disposition_reason
                    )
                    if not disclosure or disclosure.casefold() not in text.casefold():
                        add(
                            "disposition_linter",
                            "FAIL",
                            key,
                            "Include the stated limitation or bind its exact disclosure from the reply.",
                        )
        for eid in sorted(
            set(d.evidence_ids)
            | set(re.findall(r"(?<![A-Za-z0-9])E[0-9]{3,}(?![A-Za-z0-9])", text))
        ):
            source = bundle.evidence.get(eid)
            if source and source.external_source:
                add(
                    "evidence_provenance",
                    "WARN",
                    d.block_id,
                    f"{eid}: {source.provenance_kind}; source file integrity is not local controlled reproduction.",
                )
            if (
                eid not in bundle.evidence
                or bundle.evidence[eid].validation_status != "validated"
            ):
                add(
                    "evidence_ref_linter",
                    "FAIL",
                    d.block_id,
                    f"{eid} is missing or not validated; remove the citation.",
                )
        if REF.search(text):
            add(
                "basic_ref_linter",
                "FAIL",
                d.block_id,
                "Replace the empty or unresolved structural reference.",
            )
        urls = URL.findall(text)
        if urls and (
            not venue.allow_external_links
            or (venue.anonymous and any(not neutral_reference(url) for url in urls))
        ):
            add(
                "anonymity_linter",
                "FAIL",
                d.block_id,
                "Remove or manually anonymize the external URL.",
            )
        cues = list(IDENTITY.finditer(text)) if venue.anonymous else []
        if venue.anonymous and (
            EMAIL.search(text)
            or any(not generic_reviewer_thanks(text, cue.start()) for cue in cues)
        ):
            add(
                "anonymity_linter",
                "FAIL",
                d.block_id,
                "Remove identifying email, affiliation, author or acknowledgment cues.",
            )
        elif cues:
            add(
                "anonymity_linter",
                "WARN",
                d.block_id,
                "Generic thanks to the reviewer; verify anonymity during human review.",
            )
    for key in sorted(
        {i.id for i in bundle.issues.values() if i.status != "rejected"} - covered
    ):
        add(
            "coverage_linter",
            "FAIL",
            key,
            "Non-rejected issue lacks an eligible response block.",
        )
    for reviewer in sorted(set(bundle.archive.reviewers.values()) - reviewers):
        add(
            "coverage_linter",
            "FAIL",
            reviewer,
            "Reviewer is not covered by a mapped response.",
        )
    for rule in (
        *RULES,
        *(
            ("latex_ref_linter", "latex_build_linter", "version_sync_linter")
            if bundle.requires_build
            else ()
        ),
    ):
        if not any(f.rule == rule for f in findings):
            add(rule, "PASS", "workspace", "No violations detected.")
    add("anonymity_linter", "WARN", "workspace", REMINDER)
    return AuditReport(findings=findings)


def neutral_reference(url: str) -> bool:
    try:
        parts = urlsplit(url)
        return (
            parts.scheme in {"http", "https"}
            and parts.hostname in {"doi.org", "arxiv.org"}
            and not parts.username
        )
    except ValueError:
        return False


def audit(
    project: Project,
    *,
    actor: str = "controller",
    reason: str = "Run deterministic audit",
    dry_run: bool = False,
    reuse: bool = False,
) -> AuditReport:
    return Responses(project).audit(check, actor, reason, dry_run=dry_run, reuse=reuse)


def preview(project: Project, *, dry_run: bool = False) -> dict[str, Any]:
    return Responses(project).preview(check, dry_run=dry_run)
