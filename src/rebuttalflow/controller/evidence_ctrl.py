import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from rebuttalflow.controller.artifacts import workspace_file
from rebuttalflow.controller.project import Project, StateError
from rebuttalflow.controller.reviews import check_version
from rebuttalflow.controller.task_ctrl import Intent, TaskRecord, problem
from rebuttalflow.models.claim import Claim, ClaimRecord
from rebuttalflow.models.dispatch import AgentDispatchRecord
from rebuttalflow.models.evidence import EvidenceRecord
from rebuttalflow.models.run import RunManifest
from rebuttalflow.state.experiment import human
from rebuttalflow.state.research import ResearchChange
from rebuttalflow.state.snapshot import Projection
from rebuttalflow.state.workspace import Workspace


def load_claim(path: Path) -> Claim:
    return Claim.model_validate_json(path.read_bytes())


@dataclass
class Sample:
    run: RunManifest
    metrics: bytes
    error: str | None
    repair_dispatch: AgentDispatchRecord | None = None


def samples(ws: Workspace, s: Projection, t: TaskRecord) -> list[Sample]:
    result = []
    for r in s.runs.items.values():
        if r.task_id != t.task_id or (
            r.protocol_version != t.protocol_version
            and r.protocol_hash != t.protocol_hash
        ):
            continue
        folder = f"runs/{r.run_id}"
        metrics = b""
        error = None
        repair_dispatch = None
        try:
            manifest = RunManifest.model_validate_json(
                workspace_file(ws, folder + "/manifest.json").read_bytes()
            )
            metrics = workspace_file(ws, folder + "/metrics.json").read_bytes()
            if (
                manifest != r
                or r.metrics_path != folder + "/metrics.json"
                or r.metrics_sha256 != "sha256:" + hashlib.sha256(metrics).hexdigest()
            ):
                error = "manifest, metrics path or metrics checksum differs from archived run event"
            if r.code_patch_sha256:
                with workspace_file(ws, folder + "/code.patch").open("rb") as patch:
                    if (
                        "sha256:" + hashlib.file_digest(patch, "sha256").hexdigest()
                        != r.code_patch_sha256
                    ):
                        error = "code patch checksum differs from archived run event"
            elif r.worktree_dirty:
                error = "dirty worktree has no committed code patch checksum"
            if r.auto_repair_record is not None:
                key = r.auto_repair_record.get("dispatch_id")
                dispatch = s.dispatches.items.get(key) if isinstance(key, str) else None
                if dispatch is None:
                    error = "repair dispatch is missing from the audit log"
                else:
                    path = workspace_file(
                        ws, f"dispatches/{dispatch.dispatch_id}/manifest.json"
                    )
                    if (
                        AgentDispatchRecord.model_validate_json(path.read_bytes())
                        != dispatch
                    ):
                        error = "repair dispatch manifest differs from the audit log"
                    else:
                        repair_dispatch = dispatch
        except (OSError, ValidationError, StateError) as exc:
            error = f"missing or invalid run archive ({type(exc).__name__})"
        result.append(Sample(r, metrics, error, repair_dispatch))
    return result


def current(ws: Workspace, s: Projection, e: EvidenceRecord) -> bool:
    try:
        published = workspace_file(ws, f"evidence/{e.evidence_id}/evidence.json")
        if EvidenceRecord.model_validate_json(published.read_bytes()) != e:
            return False
        if e.external_source:
            source = workspace_file(
                ws, f"evidence/{e.evidence_id}/source.txt"
            ).read_bytes()
            return (
                "sha256:" + hashlib.sha256(source).hexdigest()
                == e.external_source.file_sha256
            )
    except (StateError, ValidationError, OSError):
        return False
    t = s.tasks.items.get(e.task_id or "")
    if not t or t.protocol_hash != e.protocol_hash:
        return False
    observations = samples(ws, s, t)
    return [x.run.run_id for x in observations] == e.source_run_ids and all(
        not x.error for x in observations
    )


class EvidenceController:
    def __init__(self, project: Project):
        self.project = project

    def validate(
        self,
        key: str,
        checker: Callable[[str, TaskRecord, list[Sample]], EvidenceRecord],
        intent: Intent,
        expected_version: int | None = None,
    ) -> EvidenceRecord:
        with self.project.session(write=True, dry_run=intent.dry) as s:
            t = s.tasks.items.get(key)
            if not t or not t.protocol_hash:
                raise problem("task", "A locked task with archived runs is required", 4)
            if expected_version is not None:
                check_version(t.version, expected_version, key)
            source = samples(self.project.workspace, s, t)
            if not source or any(not x.run.finished_at for x in source):
                raise problem(
                    "runs", "Wait for a finished, archived run before validation", 4
                )
            eid = (
                f"E{max((int(k[1:]) for k in s.research.evidence), default=0) + 1:03d}"
            )
            result = checker(eid, t, source)
            for prior in reversed(s.research.evidence.values()):
                if (
                    prior.task_id == key
                    and prior.source_run_ids == result.source_run_ids
                    and prior.validation_report == result.validation_report
                    and prior.protocol_hash == t.protocol_hash
                ):
                    return prior
            self.project.research(
                s,
                ResearchChange(operation="validate", evidence=result),
                intent.actor,
                intent.reason,
                dry_run=intent.dry,
            )
            return result

    def verify(self, key: str, version: int, intent: Intent) -> EvidenceRecord:
        human(intent.actor)
        with self.project.session(write=True, dry_run=intent.dry) as s:
            old = s.research.evidence.get(key)
            if not old or not current(self.project.workspace, s, old):
                raise problem(
                    "evidence",
                    "Unknown or stale evidence; validate the current run set",
                    4,
                )
            check_version(old.version, version, key)
            new = old.model_copy(
                update={"human_verified": True, "version": version + 1}
            )
            self.project.research(
                s,
                ResearchChange(operation="verify", evidence=new),
                intent.actor,
                intent.reason,
                dry_run=intent.dry,
            )
            return new

    def mapping(self, claim: Claim, version: int, intent: Intent) -> ClaimRecord:
        with self.project.session(write=True, dry_run=intent.dry) as s:
            old = s.research.claims.get(claim.claim_id)
            check_version(old.version if old else 0, version, claim.claim_id)
            new = ClaimRecord(**claim.model_dump(), version=version + 1)
            self.project.research(
                s,
                ResearchChange(operation="map", claim=new),
                intent.actor,
                intent.reason,
                dry_run=intent.dry,
            )
            return new

    def confirm(self, key: str, version: int, intent: Intent) -> ClaimRecord:
        human(intent.actor)
        with self.project.session(write=True, dry_run=intent.dry) as s:
            old = s.research.claims.get(key)
            if not old:
                raise problem("claim", "Register a claim mapping first", 2)
            check_version(old.version, version, key)
            for eid in old.supporting_evidence_ids + old.contradicting_evidence_ids:
                if not current(self.project.workspace, s, s.research.evidence[eid]):
                    raise problem("claim", "Source evidence is stale", 4)
            new = old.model_copy(
                update={"version": version + 1, "confirmed_by": intent.actor}
            )
            self.project.research(
                s,
                ResearchChange(operation="confirm", claim=new),
                intent.actor,
                intent.reason,
                dry_run=intent.dry,
            )
            return new
