"""Lightweight workspace commands. A write uses one project session and one durable event."""

from __future__ import annotations

import builtins
import csv
import hashlib
import io
import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from uuid import NAMESPACE_URL, uuid5

from pydantic import JsonValue, TypeAdapter

from rebuttalflow.controller.artifacts import read_raw
from rebuttalflow.controller.project import Project
from rebuttalflow.models.adaptation import ImpactAnalysisReport, StalenessReport
from rebuttalflow.models.evidence import EvidenceRecord, ExternalResultSource
from rebuttalflow.models.project import ProjectManifest
from rebuttalflow.state.domain import (
    IDS,
    MODELS,
    Command,
    Plan,
    Record,
    records,
    reeval_basis,
    require,
)
from rebuttalflow.state.errors import StateError
from rebuttalflow.state.errors import check_version as version
from rebuttalflow.state.impact import analyze_impact
from rebuttalflow.state.projection import Projection
from rebuttalflow.state.staleness import evaluate_staleness


def legacy(s: Projection) -> list[tuple[str, dict[str, Any]]]:
    groups: dict[str, list[str]] = defaultdict(list)
    result: list[tuple[str, dict[str, Any]]] = []

    def ident(prefix: str, text: str) -> str:
        return prefix + "_legacy_" + hashlib.sha256(text.encode()).hexdigest()

    for i in sorted(s.issues.items.values(), key=lambda x: x.id):
        if i.cluster:
            groups[i.cluster].append(i.id)
        if i.response_strategy:
            result.append(
                (
                    "strategy",
                    {
                        "strategy_id": ident("STR", i.id),
                        "issue_ids": [i.id],
                        "cluster_id": ident("CL", i.cluster) if i.cluster else None,
                        "strategy_type": "experiment"
                        if i.route == "empirical"
                        else i.route or "mixed",
                        "rationale": i.response_strategy,
                        "expected_outcome": i.response_strategy,
                    },
                )
            )
    return [
        (
            "cluster",
            {
                "cluster_id": ident("CL", title),
                "title": title,
                "summary": title,
                "issue_ids": ids,
            },
        )
        for title, ids in sorted(groups.items())
    ] + result


class Domain:
    def __init__(self, project: Project):
        self.project = project

    def show_project(self, *, dry_run: bool = False) -> ProjectManifest | None:
        with self.project.session(dry_run=dry_run) as s:
            return s.project or self.project.seed()

    def update_project(
        self,
        data: dict[str, Any],
        expected_version: int,
        actor: str,
        reason: str,
        *,
        dry_run: bool = False,
    ) -> ProjectManifest:
        with self.project.session(write=True, dry_run=dry_run) as s:
            old = s.project or self.project.seed()
            require(old, "project", "Migrate the legacy workspace first")
            assert old
            version(old.version, expected_version, old.project_id)
            require(
                not (
                    set(data)
                    & {
                        "project_id",
                        "created_at",
                        "updated_at",
                        "version",
                        "schema_version",
                    }
                ),
                "project",
                "Identity and version are controller-owned",
            )
            now = datetime.now(UTC)
            new = ProjectManifest.model_validate(
                {
                    **old.model_dump(),
                    **data,
                    "version": expected_version + 1,
                    "updated_at": now,
                }
            )
            self.project.commit_domain(
                s,
                "project",
                old.project_id,
                "metadata",
                Command(
                    expected_version=expected_version,
                    data=new.model_dump(mode="json"),
                    seed=old if not s.project else None,
                ),
                actor,
                reason,
                dry_run,
                now,
            )
            return new

    def migrate(self, *, dry_run: bool = False) -> dict[str, Any]:
        with self.project.session(write=True, dry_run=dry_run) as s:
            created = []
            if not s.project and not self.project.seed():
                cfg = self.project.validate_config()
                # Historical event identity survives moving a project before migration.
                first = min(s.marks.values(), default=None)
                now = first[1] if first else datetime(1970, 1, 1, tzinfo=UTC)
                identity = (
                    first[2] if first else str(self.project.workspace.project_dir)
                )
                manifest = ProjectManifest(
                    project_id="project_" + uuid5(NAMESPACE_URL, identity).hex,
                    created_at=now,
                    updated_at=now,
                    venue=cfg.venue.name,
                    forum_id=cfg.openreview.forum_id,
                )
                self.project.commit_domain(
                    s,
                    "project",
                    manifest.project_id,
                    "metadata",
                    Command(expected_version=0, data=manifest.model_dump(mode="json")),
                    "controller",
                    "Migrate project identity",
                    dry_run,
                )
                created.append(manifest.project_id)
            for kind, data in legacy(s):
                key = data[IDS[kind]]
                if key in records(s, kind):
                    continue
                self._propose(
                    s, kind, data, 0, "controller", "Migrate legacy proposal", dry_run
                )
                created.append(key)
            return {"created": created, "dry_run": dry_run}

    def list(self, kind: str, *, dry_run: bool = False) -> list[Record]:
        with self.project.session(dry_run=dry_run) as s:
            values = dict(records(s, kind))
            if kind == "cluster":
                for typ, v in legacy(s):
                    if typ == kind:
                        values.setdefault(
                            v["cluster_id"], MODELS[kind].model_validate(v)
                        )
            return [values[k] for k in sorted(values)]

    def show(self, kind: str, key: str, *, dry_run: bool = False) -> Record:
        for r in self.list(kind, dry_run=dry_run):
            if getattr(r, IDS[kind]) == key:
                return r
        raise StateError(
            "not_found", kind, key, "Use list to inspect available records.", 2
        )

    def _propose(
        self,
        s: Projection,
        kind: str,
        data: dict[str, Any],
        expected_version: int,
        actor: str,
        reason: str,
        dry: bool,
        diff: str | None = None,
    ) -> Record:
        require(kind in MODELS, "kind", "Unknown proposal kind")
        if kind == "reevaluation" and "impact_id" not in data:
            ids = TypeAdapter(list[str]).validate_python(
                data.get("trigger_evidence_ids")
            )
            require(ids, "trigger_evidence_ids", "Select evidence")
            data = {**data, "impact_id": reeval_basis(s, ids)}
        r = MODELS[kind].model_validate({**data, "version": expected_version + 1})
        key = getattr(r, IDS[kind])
        self.project.commit_domain(
            s,
            kind,
            key,
            "propose",
            Command(
                expected_version=expected_version,
                data=r.model_dump(mode="json"),
                attachment=diff,
            ),
            actor,
            reason,
            dry,
        )
        return r

    def propose(
        self,
        kind: str,
        data: dict[str, Any],
        expected_version: int,
        actor: str,
        reason: str,
        *,
        dry_run: bool = False,
        diff: str | None = None,
    ) -> Record:
        with self.project.session(write=True, dry_run=dry_run) as s:
            return self._propose(
                s, kind, data, expected_version, actor, reason, dry_run, diff
            )

    def confirm_plan_batch(
        self, data: dict[str, Any], actor: str, reason: str, *, dry_run: bool = False
    ) -> Plan:
        plan = Plan.model_validate(data)
        with self.project.session(write=True, dry_run=dry_run) as s:
            if plan.issues and s.outer.reviews:
                read_raw(self.project.workspace, s.outer.reviews[-1])
            self.project.commit_domain(
                s,
                "plan",
                "workspace",
                "confirm",
                Command(expected_version=0, data=plan.model_dump()),
                actor,
                reason,
                dry_run,
            )
            return plan

    def transition(
        self,
        kind: str,
        key: str,
        target: str,
        expected_version: int,
        actor: str,
        reason: str,
        *,
        dry_run: bool = False,
        build_id: str | None = None,
    ) -> Record:
        require(kind in MODELS, "kind", "Unknown lifecycle")
        with self.project.session(write=True, dry_run=dry_run) as s:
            self.project.commit_domain(
                s,
                kind,
                key,
                target,
                Command(
                    expected_version=expected_version,
                    data={"build_id": build_id} if build_id else {},
                ),
                actor,
                reason,
                dry_run,
            )
            result: Record = records(s, kind)[key]
            return result

    def propose_adaptation(
        self,
        data: dict[str, Any],
        expected_version: int,
        actor: str,
        reason: str,
        *,
        dry_run: bool = False,
    ) -> Record:
        return self.propose(
            "reevaluation", data, expected_version, actor, reason, dry_run=dry_run
        )

    def confirm_adaptation(
        self,
        key: str,
        expected_version: int,
        actor: str,
        reason: str,
        *,
        dry_run: bool = False,
    ) -> Record:
        return self.transition(
            "reevaluation",
            key,
            "confirmed",
            expected_version,
            actor,
            reason,
            dry_run=dry_run,
        )

    def disposition(
        self,
        key: str,
        value: str,
        explanation: str | None,
        expected_version: int,
        actor: str,
        *,
        dry_run: bool = False,
    ) -> None:
        with self.project.session(write=True, dry_run=dry_run) as s:
            self.project.commit_domain(
                s,
                "issue",
                key,
                "disposition",
                Command(
                    expected_version=expected_version,
                    data={"disposition": value, "disposition_reason": explanation},
                ),
                actor,
                explanation or "Record issue disposition",
                dry_run,
            )

    def record_external_result(
        self,
        path: Path,
        issue_ids: builtins.list[str],
        actor: str,
        environment_note: str | None = None,
        *,
        expected_version: int,
        dry_run: bool = False,
        evidence_id: str | None = None,
        provenance_kind: Literal[
            "external_import", "manuscript_existing"
        ] = "external_import",
        claim_impacts: dict[str, Any] | None = None,
    ) -> EvidenceRecord:
        raw = path.read_bytes()
        try:
            content = raw.decode("utf-8")
            value = content.removeprefix("\ufeff")
            suffix = path.suffix.lower()
            metrics: dict[str, JsonValue]
            if suffix == ".json":

                def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
                    result = dict(pairs)
                    if len(result) != len(pairs):
                        raise ValueError("Duplicate JSON key")
                    return result

                parsed = TypeAdapter(JsonValue).validate_python(
                    json.loads(value, object_pairs_hook=unique)
                )
                metrics = parsed if isinstance(parsed, dict) else {"results": parsed}
            elif suffix == ".csv":
                rows = csv.DictReader(io.StringIO(value, newline=""), strict=True)
                require(
                    rows.fieldnames
                    and all(rows.fieldnames)
                    and len(set(rows.fieldnames)) == len(rows.fieldnames),
                    "CSV",
                    "Duplicate or missing columns",
                )
                table = list(rows)
                require(
                    table
                    and all(
                        None not in row and None not in row.values() for row in table
                    ),
                    "CSV",
                    "Ragged or empty results",
                )
                metrics = {"rows": TypeAdapter(JsonValue).validate_python(table)}
            else:
                require(
                    suffix in {".md", ".markdown"} and value.strip(),
                    "source_path",
                    "Expected CSV, JSON or Markdown",
                )
                metrics = {"markdown": value}
            json.dumps(metrics, allow_nan=False)
        except (UnicodeError, ValueError, csv.Error) as exc:
            raise StateError(
                "invalid_result",
                str(path),
                "Invalid UTF-8 or result format",
                "Check the source table.",
                2,
            ) from exc
        with self.project.session(write=True, dry_run=dry_run) as s:
            eid = (
                evidence_id
                or f"E{max((int(k[1:]) for k in s.research.evidence), default=0) + 1:03d}"
            )
            now = datetime.now(UTC)
            src = ExternalResultSource(
                source_path=str(path),
                file_sha256="sha256:" + hashlib.sha256(raw).hexdigest(),
                imported_by=actor,
                imported_at=now,
                environment_note=environment_note,
                linked_issue_ids=issue_ids,
                claim_impacts=claim_impacts or {},
            )
            ev = EvidenceRecord(
                evidence_id=eid,
                issue_ids=issue_ids,
                metrics=metrics,
                external_source=src,
                provenance_kind=provenance_kind,
                validation_status="validated",
                validation_report={
                    "source_integrity": True,
                    "local_execution_verified": False,
                },
                interpretation="Imported source; not a controlled local reproduction.",
                markdown_table=value,
                latex_table="",
            )
            self.project.commit_domain(
                s,
                "evidence",
                eid,
                "import",
                Command(
                    expected_version=expected_version,
                    data=ev.model_dump(mode="json"),
                    attachment=content,
                ),
                actor,
                "Import " + provenance_kind,
                dry_run,
                now,
            )
            return ev

    def impact(
        self, kind: str, key: str, *, dry_run: bool = False
    ) -> ImpactAnalysisReport:
        with self.project.session(dry_run=dry_run) as s:
            return analyze_impact(s, kind, key)

    def stale(self, *, dry_run: bool = False) -> StalenessReport:
        with self.project.session(dry_run=dry_run) as s:
            return evaluate_staleness(s)
