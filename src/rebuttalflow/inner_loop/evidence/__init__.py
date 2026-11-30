"""Check every attempt and every planned cell; never infer support for a claim."""

import itertools
import json
import math
import statistics
from collections import defaultdict

from pydantic import JsonValue, ValidationError

from rebuttalflow.controller.evidence_ctrl import Sample
from rebuttalflow.controller.task_ctrl import TaskRecord
from rebuttalflow.models.evidence import EvidenceRecord, EvidenceStatus, Measurements
from rebuttalflow.models.run import RunStatus


def _collect_raw_negatives(run_id: str, raw: bytes, negatives: list[str]) -> None:
    """Appends negative numeric entries found in raw metrics JSON.

    Args:
        run_id: Run identifier used to prefix recorded diagnostics.
        raw: Raw bytes read from the run's metrics file.
        negatives: Output list collecting formatted negative metric notices.
    """
    try:
        obj = json.loads(raw)
    except (ValueError, UnicodeError):
        return
    if not isinstance(obj, dict):
        return
    raw_rows = obj.get("observations")
    for idx, item in enumerate(raw_rows if isinstance(raw_rows, list) else [obj]):
        values = item.get("metrics", item) if isinstance(item, dict) else None
        if isinstance(values, dict):
            negatives.extend(
                f"{run_id}: row {idx} {k}={v}"
                for k, v in values.items()
                if isinstance(v, (float, int)) and not isinstance(v, bool) and v < 0
            )


def _repair_links(inputs: list[Sample]) -> dict[str, str]:
    """Map each audited retry to the failed attempt it replaces, starting at successes."""
    by_id = {sample.run.run_id: sample for sample in inputs}
    links: dict[str, str] = {}
    stack = [
        sample
        for sample in inputs
        if sample.run.status == RunStatus.SUCCEEDED and not sample.error
    ]
    visited = {sample.run.run_id for sample in stack}
    while stack:
        current = stack.pop()
        rec = current.run.auto_repair_record
        if not isinstance(rec, dict):
            continue
        prev_id = rec.get("previous_run")
        dispatch = current.repair_dispatch
        if (
            not isinstance(prev_id, str)
            or prev_id in visited
            or prev_id not in by_id
            or rec.get("reason") != "engineering_error"
            or rec.get("sensitive_paths_touched") is not False
            or dispatch is None
            or dispatch.dispatch_id != rec.get("dispatch_id")
            or dispatch.role != "repair"
            or dispatch.target_entity_type != "task"
            or dispatch.target_entity_id != current.run.task_id
            or dispatch.adapter == "manual"
            or dispatch.status != "succeeded"
            or dispatch.exit_code != 0
            or dispatch.guard_violations
        ):
            continue
        prev = by_id[prev_id]
        if (
            prev.error
            or prev.run.status != RunStatus.FAILED
            or prev.run.failure_reason != "engineering_error"
            or prev.run.task_id != current.run.task_id
            or prev.run.protocol_hash != current.run.protocol_hash
            or prev.run.protocol_version != current.run.protocol_version
            or not prev.run.finished_at
            or not (
                prev.run.finished_at
                <= dispatch.started_at
                <= dispatch.finished_at
                <= current.run.started_at
            )
        ):
            continue
        visited.add(prev_id)
        links[current.run.run_id] = prev_id
        stack.append(prev)
    return links


def tex(value: str) -> str:
    escapes = {c: "\\" + c for c in "&%$#_{}"}
    escapes.update(
        {
            "\\": r"\textbackslash{}",
            "~": r"\textasciitilde{}",
            "^": r"\textasciicircum{}",
        }
    )
    return "".join(escapes.get(c, c) for c in value.replace("\n", " "))


def assess(eid: str, t: TaskRecord, inputs: list[Sample]) -> EvidenceRecord:
    proto = t.protocol
    expected = (
        set(itertools.product(proto.baselines, proto.variables, proto.seeds))
        if proto
        else set()
    )
    seen: set[tuple[str, str, int]] = set()
    errors: dict[str, list[str]] = {
        k: []
        for k in (
            "execution",
            "protocol",
            "metadata",
            "coverage",
            "fairness",
            "archives",
        )
    }
    negatives: list[str] = []
    failed: list[str] = []
    datasets: set[str | None] = set()
    hardware: set[tuple[str, ...]] = set()
    precisions: set[str] = set()
    data: dict[tuple[str, str, str], list[float]] = defaultdict(list)
    links = _repair_links(inputs)
    repaired = set(links.values())
    if not expected or not proto or not proto.metrics:
        errors["coverage"].append(
            "Declare nonempty baselines, variables, seeds and metrics in the protocol."
        )
    for sample in inputs:
        r = sample.run
        datasets.add(r.dataset_checksum)

        def fail(check: str, detail: str, run_id: str = r.run_id) -> None:
            errors[check].append(f"{run_id}: {detail}")

        if sample.error:
            fail("archives", sample.error)
        if r.status != "succeeded":
            failed.append(r.run_id)
            if r.run_id not in repaired:
                fail(
                    "execution",
                    f"status={r.status}; {r.failure_reason or 'inspect logs'}",
                )
        if r.auto_repair_record is not None and r.run_id not in links:
            fail("execution", "Retry has no verified repair link to its failed attempt")
        if (
            r.protocol_hash != t.protocol_hash
            or r.protocol_version != t.protocol_version
        ):
            fail("protocol", "Run must match the locked protocol version and hash")
        for field in ("git_commit", "dataset_checksum", "config_checksum", "seed"):
            if getattr(r, field) is None or getattr(r, field) == "":
                fail("metadata", f"Missing {field}")
        if proto and (
            r.seed not in proto.seeds
            or (proto.dataset.checksum and r.dataset_checksum != proto.dataset.checksum)
        ):
            fail("metadata", "Run seed or dataset checksum does not match lock")
        hw = tuple(sorted(str(g.get("model") or "") for g in r.gpu_allocation))
        if "" in hw or len(hw) != t.budget.gpu_count:
            fail("fairness", "Record the allocated hardware model/count")
        hardware.add(hw)
        if r.run_id in repaired:
            _collect_raw_negatives(r.run_id, sample.metrics, negatives)
            continue
        try:
            rows = Measurements.model_validate_json(sample.metrics).observations
        except ValidationError as exc:
            # One invalid cell rejects the whole input, but must not hide other adverse observations.
            _collect_raw_negatives(r.run_id, sample.metrics, negatives)
            for err in exc.errors(include_input=False, include_url=False):
                fail(
                    "coverage",
                    f"{'.'.join(map(str, err['loc'])) or 'metrics.json'}: {err['msg']}",
                )
            continue
        for row in rows:
            cell = (row.baseline, row.variable, row.seed)
            if cell in seen or cell not in expected:
                fail("coverage", f"Duplicate or unplanned cell {cell}")
            seen.add(cell)
            precisions.add(row.precision)
            if (
                not proto
                or sorted(row.fixed_variables) != sorted(proto.fixed_variables)
                or row.protocol_deviation is not None
                or any(
                    v.startswith("precision=") and v.split("=", 1)[1] != row.precision
                    for v in row.fixed_variables
                )
            ):
                fail(
                    "fairness",
                    f"{cell}: inconsistent fixed variables or declared deviation",
                )
            if proto and set(row.metrics) != set(proto.metrics):
                fail("coverage", f"{cell}: report exactly {proto.metrics}")
            for name, value in row.metrics.items():
                if value < 0:
                    negatives.append(f"{r.run_id}: {cell} {name}={value:g}")
                data[(row.baseline, row.variable, name)].append(value)
    if expected - seen:
        errors["coverage"].append(f"Missing planned cells: {sorted(expected - seen)}")
    if len(hardware) > 1 or len(precisions) > 1 or len(datasets) > 1:
        errors["fairness"].append(
            "Hardware, dataset checksum or numerical precision differs between conditions"
        )
    stats: dict[tuple[str, str, str], tuple[float, float | None, float, int]] = {}
    if not any(errors.values()):
        for key, xs in sorted(data.items()):
            try:
                mean = statistics.mean(xs)
                sd = statistics.stdev(xs) if len(xs) > 1 else None
                ordered = sorted(xs)
                # Avoid overflow when averaging the central two finite values.
                med = statistics.mean(ordered[(len(xs) - 1) // 2 : len(xs) // 2 + 1])
                if not all(math.isfinite(x) for x in (mean, sd, med) if x is not None):
                    raise OverflowError
                stats[key] = (mean, sd, med, len(xs))
            except OverflowError:
                errors["coverage"].append(
                    f"{key}: descriptive statistics exceed the finite numeric range"
                )
    passed = not any(errors.values())
    report: dict[str, JsonValue] = {k: not v for k, v in errors.items()}
    report.update(
        diagnostics=[msg for messages in errors.values() for msg in messages],
        failed_runs=list(failed),
        negative_results=list(negatives),
    )
    header = ["Baseline", "Variable", "Metric", "Mean", "SD", "Median", "n"]
    md = ["| " + " | ".join(header) + " |", "| " + " | ".join(["---"] * 7) + " |"]
    latex = [
        r"\begin{tabular}{lllrrrr}",
        r"\toprule",
        " & ".join(header) + r" \\",
        r"\midrule",
    ]
    summary: list[JsonValue] = []
    if passed:
        for (base, var, metric), (mean, sd, med, n) in stats.items():
            summary.append(
                {
                    "baseline": base,
                    "variable": var,
                    "metric": metric,
                    "mean": mean,
                    "std": sd,
                    "median": med,
                    "n": n,
                }
            )
            cells = [
                base,
                var,
                metric,
                f"{mean:.6g}",
                "NA" if sd is None else f"{sd:.6g}",
                f"{med:.6g}",
                str(n),
            ]
            md.append(
                "| "
                + " | ".join(v.replace("|", r"\|").replace("\n", " ") for v in cells)
                + " |"
            )
            latex.append(" & ".join(map(tex, cells)) + r" \\")
    latex.extend([r"\bottomrule", r"\end{tabular}"])
    interpretation = (
        f"# {eid}: {'validated' if passed else 'rejected'}\n\n{len(inputs)} run(s); {len(failed)} failed; {len(negatives)} negative measurements.\n\n"
        + "Descriptive results only. Interpretation and claim support require human review.\n"
        + "\n".join("- " + x for msgs in errors.values() for x in msgs)
        + "\n"
    )
    return EvidenceRecord(
        evidence_id=eid,
        task_id=t.task_id,
        protocol_hash=t.protocol_hash or "",
        source_run_ids=[s.run.run_id for s in inputs],
        issue_ids=t.linked_issue_ids,
        metrics={"summary": summary},
        validation_report=report,
        validation_status=EvidenceStatus.VALIDATED
        if passed
        else EvidenceStatus.REJECTED,
        interpretation=interpretation,
        markdown_table="\n".join(md) + "\n",
        latex_table="\n".join(latex) + "\n",
        artifact_paths=[
            f"evidence/{eid}/interpretation.md",
            f"results/tables/{eid}.md",
            f"results/tables/{eid}.tex",
        ],
    )
