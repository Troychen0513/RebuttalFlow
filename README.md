<div align="center">

<img src="website/public/mark.svg" width="56" height="56" alt="RebuttalFlow mark" />

# RebuttalFlow

**An External Research Workflow Orchestration Framework for Coding Agents**

*Not another coding agent. Not a prompt pack. A deterministic, file-first harness that orchestrates Claude Code & Codex from reviewer quote to locked experiment, audited evidence, and hash-bound submission.*

<p>
  <a href="https://zhoujun-ye.github.io/RebuttalFlow/">
    <img src="https://img.shields.io/badge/Live_Studio-Try_Interactive_Demo-2563EB?style=for-the-badge" alt="Live Interactive Studio" />
  </a>
  <a href="#15-second-offline-demo">
    <img src="https://img.shields.io/badge/Python-3.11%2B-0F172A?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11+" />
  </a>
  <a href="docs/01_architecture.md">
    <img src="https://img.shields.io/badge/Embedded_LLM_SDKs-0-059669?style=for-the-badge" alt="Zero Embedded LLM SDKs" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/License-MIT-475569?style=for-the-badge" alt="MIT License" />
  </a>
  <a href="https://github.com/Zhoujun-Ye/RebuttalFlow/stargazers">
    <img src="https://img.shields.io/github/stars/Zhoujun-Ye/RebuttalFlow?style=for-the-badge&color=F59E0B&labelColor=0F172A" alt="GitHub Stars" />
  </a>
</p>

<p>
  <strong>English</strong> · <a href="README.zh-CN.md">简体中文</a>
  &nbsp;&nbsp;|&nbsp;&nbsp;
  <a href="https://zhoujun-ye.github.io/RebuttalFlow/"><strong>🚀 Interactive Studio ↗</strong></a> ·
  <a href="#quickstart">⚡ Quickstart</a> ·
  <a href="docs/cli-guide.md">📖 CLI Guide</a> ·
  <a href="docs/01_architecture.md">🏗️ Architecture</a>
</p>

<br />

<a href="https://zhoujun-ye.github.io/RebuttalFlow/">
  <img src="docs/assets/workflow-studio.png" width="100%" alt="RebuttalFlow Workflow Studio paused at Confirm Triage, showing the eight-node canvas, Node Inspector, and live events.jsonl console" />
</a>

<sub>
  <strong>Click the Studio to try it live (zero setup, no account required):</strong>
  watch an 8-node rebuttal run pause at <code>HITL gate 01</code>, see the Critic send a cherry-picked draft back for revision, and try tampering with 1 character at <code>HITL gate 02</code> to trigger a hash-mismatch block.
</sub>

</div>

---

## Why RebuttalFlow?

Coding agents like **Claude Code** and **Codex** are great at writing scripts and drafting prose—but academic rebuttals fail in ways that prompts alone cannot prevent: silent protocol edits, cherry-picked runs, unverified citations, broken state after a crash, or accidental writes to OpenReview.

**RebuttalFlow wraps your existing coding agents in a deterministic Python control plane.**

| Capability | Raw Coding Agent | Prompt / Skill Pack | **RebuttalFlow** |
| :--- | :--- | :--- | :--- |
| **State & crash recovery** | Ephemeral chat history | Best-effort markdown notes | Append-only `events.jsonl` + `filelock` + atomic snapshot rebuild |
| **Experiment integrity** | Can silently tweak metrics or hyperparameters | Relies on prompt obedience | Canonical `protocol_hash` lock + Git Worktree + sensitive-path diff guard |
| **Negative & failed runs** | Easily overwritten or omitted | Manually policed | Immutable per-run archives; reversals & failures cannot be suppressed |
| **Response verification** | Single-pass self-check | Soft rubric | Independent Critic loop + deterministic linters (length, coverage, citations, anonymity, PDF hash) |
| **OpenReview publishing** | Risk of credential exposure | No permission boundary | Air-gapped `publisher/` reachable only via `cli/` after one-time `content_hash` human approval |
| **Agent lock-in** | Single runtime | Tied to one tool | **0 embedded LLM SDKs** — dispatches Claude Code, Codex, Mock, or Manual workers |

---

## Catching a Cherry-Picked First Draft

In the built-in [offline demo](examples/rebuttal_demo/README.md), Reviewer **R1** asks:

> *Would offsets binned into ranges beat continuous offsets even if order were irrelevant?*

The locked paired experiment runs across 3 seeds × 256 paired draws (`E001`). Here is what the measured grid shows *(offline simulated observations, not paper results)*:

| Pair condition | Binned offset accuracy | Continuous offset accuracy | Outcome |
| :--- | :---: | :---: | :--- |
| **Ordered** | **82.3%** | 74.9% | Binned leads |
| **Unordered** | 73.7% | **78.0%** | **Ranking reverses** |

Author **v1** reported only the favorable ordered slice. The independent **Critic** rejected v1 (`verdict: "revise"`) and forced v2 ([`R1-final.md`](examples/rebuttal_demo/reference/R1-final.md)) to report the reversal and narrow the claim—verified against the exact numbers in [`critiques.json`](examples/rebuttal_demo/reference/critiques.json):

```diff
  With matched draws on ordered pairs, bucket accuracy was 82.3% versus
- 74.9% for a continuous offset. [E001, C001]
+ 74.9% for a continuous offset. On unordered pairs the bucket and
+ continuous scores were 73.7% and 78.0%, respectively. The ordered-pair
+ advantage did not carry over. [E001, C001]
```

> Swapping `73.7%` and `78.0%` in v2 triggers `revise` again—version number alone never earns acceptance.

---

## Architecture at a Glance

RebuttalFlow strictly enforces a **Layer 0–5 acyclic dependency graph** via AST tests. External coding agents run as isolated subprocess workers with scrubbed environments; only the Python `Controller` commits state, and only the human-invoked CLI can reach `publisher/`.

```mermaid
flowchart TB
  CLI["L5 · CLI (rebuttal)"]
  ORCH["L4 · Workflow Orchestrator\n(Schedule · HITL Pause · Resume · Bounded Repair)"]
  OUT["L3 · Outer Loop\nReview Sync · Triage · Drafting · Linters · LaTeX"]
  IN["L3 · Inner Loop\nProtocol Lock · Worktree · GPU Scheduler · Evidence"]
  ADP["L3 · Agent Adapters\nClaude Code · Codex · Mock · Manual\n(Env Scrubbed · 0 LLM SDKs)"]
  CTRL["L2 · Python Controller\nSole State Writer · Budgets · Version Checks"]
  STATE["L1 · File-First State Kernel\nevents.jsonl · filelock · Atomic Snapshots"]
  MOD["L0 · Pure Pydantic v2 Models (Zero I/O)"]
  PUB["L3 · Isolated Publisher\nOne-Time content_hash + pdf_hash Gate\n(CLI-Only · Air-Gapped from Agents)"]

  CLI --> ORCH
  CLI -.->|Human approval only| PUB
  ORCH --> OUT
  ORCH --> IN
  ORCH --> ADP
  OUT --> CTRL
  IN --> CTRL
  PUB --> CTRL
  CTRL --> STATE
  STATE --> MOD
  ADP -.->|Models only · no state| MOD

  style PUB fill:#FFF1F2,stroke:#E11D48,stroke-dasharray:5 4,color:#9F1239
  style CTRL fill:#EFF6FF,stroke:#2563EB,color:#1E3A8A
  style ORCH fill:#EFF6FF,stroke:#2563EB,color:#1E3A8A
```

### Three Independent Judgments

RebuttalFlow refuses to conflate running code, trusting measurements, and proving a scientific claim:

| Judgment | What it checks | Why it stays decoupled |
| :--- | :--- | :--- |
| **1. Execution Validity** | Did the command exit cleanly within budget and edit guards? | A process can exit `0` while silently dropping a seed or omitting `metrics.json`. |
| **2. Evidence Validity** | Do all runs match `protocol_hash`, seeds, fairness controls, and non-suppression? | A complete, valid paired grid can still reverse the expected ranking. |
| **3. Claim Support** | Does the validated evidence actually support the stated paper claim? | An ordered-pair win does not justify an unordered-pair claim; human attestation is explicit. |

---

## Quickstart

### 15-Second Offline Demo

Requires **Python 3.11+** and **Git** on macOS or Linux. Runs 100% offline—**no API key, LLM, GPU, TeX, or OpenReview account needed**:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .

DEMO="$(mktemp -d)"
python examples/rebuttal_demo/run.py --output "$DEMO"
```

This replays 23 fictional reviewer questions, locks 10 experimental protocols, executes 183 seeded CPU observations in isolated Git worktrees, runs two-round Author/Critic reviews, and verifies three `submit --dry-run` payloads. Inspect the Critic-driven revision:

```sh
diff -u "$DEMO/deliverables/R1-v1.md" "$DEMO/deliverables/R1-final.md"
```

### Choose Your Workflow

| Goal | Command / Entrypoint | What to expect |
| :--- | :--- | :--- |
| **Play in the browser** | [**Open Interactive Studio ↗**](https://zhoujun-ye.github.io/RebuttalFlow/) | Zero setup. Step through all 8 nodes, HITL pauses, Critic diff, and fault injection. |
| **Inspect offline artifacts** | [`examples/rebuttal_demo/README.md`](examples/rebuttal_demo/README.md) | Full walkthrough of locked specs, run manifests, evidence tables, and dry-run payloads. |
| **Check a draft against existing results** | `rebuttal draft evidence-audit` ([public case](examples/public_evidence_audit/README.md)) | Import review excerpts, results, and an annotated draft. See supported claims, counterexamples and evidence gaps without a model or workspace. |
| **Rehearse with an external agent** | `rebuttal demo codex` or `rebuttal demo claude` ([guide](docs/cli-guide.md#run-an-external-agent-rehearsal)) | Runs 23 fictional questions through Codex or Claude Code in a macOS sandbox. Ends in dry-run. |
| **Respond to your OpenReview paper** | `rebuttal review codex URL` or `rebuttal review claude URL` ([guide](docs/cli-guide.md#respond-to-an-author-visible-openreview-forum)) | Read-only OpenReview login in your terminal; inspect and confirm review prose before sharing with the selected agent. |
| **Run the Web Studio locally** | `python website/bridge/server.py` ([guide](website/bridge/README.md)) | Loopback-only (`127.0.0.1:8765`) bridge; credentials stay in local memory, never disk or agents, no live publish. |

---

## Hardened by Fault Injection & File-First Design

<details>
<summary><strong>Click to inspect the 10 automated fault-injection guarantees &amp; <code>.rebuttal/</code> workspace layout</strong></summary>

<br />

RebuttalFlow's test suite verifies recovery and fail-closed blocks offline across 10 fault scenarios (`docs/06_verification_and_testing.md`):

- **FI-01 / FI-02 (Crash Recovery):** Mid-workflow or mid-write crash leaves `events.jsonl` intact; `rebuttal state rebuild` reconstructs byte-identical snapshots.
- **FI-03 (Concurrency):** Optimistic `--expected-version` + `filelock` prevents silent overwrites when two agents update the same issue.
- **FI-04 / FI-06 (Resource Safety):** Dead-PID GPU locks are safely reclaimed; timed-out experiments are terminated via process-group kill (`os.killpg`); OOM never silently mutates `batch_size`.
- **FI-05 (Evidence Provenance):** Missing `metrics.json`, `NaN` values, or missing seeds fail validation and block citation.
- **FI-07 / FI-10 (Agent Containment):** Editing locked protocols or `sensitive_paths` triggers `rejected_by_guard` → `needs_human_review`; `OPENREVIEW_*` and host secrets are scrubbed before spawning external agents.
- **FI-08 / FI-09 (Publish Safety):** Modifying 1 character of an approved draft or PDF immediately invalidates the approval ticket (`content_hash` mismatch); submission timeouts never optimistically mark an issue `submitted`.

```text
.rebuttal/
├── config.yaml        # Project, venue rules, sensitive paths, agent adapters, budgets
├── raw_reviews/       # Immutable OpenReview JSON snapshots & manifest
├── state/             # Controller-owned: events.jsonl (append-only) + atomic snapshots
├── tasks/ & runs/     # Locked task_spec.yaml + immutable per-run logs, patches & metrics
├── evidence/ & claims/# Validated statistical tables + human-confirmed Claim mappings
├── drafts/ & audits/  # Versioned replies, Critic round reports, deterministic lint reports
├── dispatches/        # Full audit trail of every external Coding Agent invocation
└── approvals/         # Hash-bound one-time tickets & submission receipts
```

</details>

---

## Roadmap

RebuttalFlow is built in three deliberate stages—automate known workflows reliably first, then diagnose unknown gaps, then generalize:

| Stage | Scope | Status |
| :---: | :--- | :---: |
| **A** | **Phase 0–4 · Rebuttal Workflow Orchestration** — State kernel, OpenReview sync, Triage, external agent adapters, Protocol Lock, Worktree/GPU runner, Evidence validation, LaTeX/PDF audit, Author/Critic loop, isolated Publisher & Interactive Studio. | **Implemented; offline acceptance** |
| **B** | **Phase 5 · Proactive Research Diagnosis** — Claim extraction from manuscripts, claim-coverage gap detection, falsifiable hypothesis & counterexample experiment proposals. | **Next** |
| **C** | **Phase 6 · General Research Harness** — Workflow plugin abstraction for paper reproduction, ablations, baseline comparisons, robustness evaluation & error analysis. | **Planned** |

Offline acceptance covers the public fixtures, guardrails, and mock transports. The author-facing OpenReview workflow is design-only and ends at local submission preflight; that preflight does not imply a live OpenReview post succeeded. MCP is planned, not shipped.

---

## Documentation & Contributing

| Document | Purpose |
| :--- | :--- |
| [`docs/cli-guide.md`](docs/cli-guide.md) | Complete CLI reference (`review`, `issue`, `task`, `evidence`, `paper`, `draft`, `workflow`, `approval`, `submit`) |
| [`docs/README.md`](docs/README.md) | Architecture, data schemas, state machines, security model & testing specs (`01`–`08`) |
| [`AGENTS.md`](AGENTS.md) | Golden invariants & Spec-Driven development rules for humans and Coding Agents |
| [`website/README.md`](website/README.md) | Building, verifying, and deploying the Interactive Workflow Studio |

### Citation

If RebuttalFlow is useful for your research workflow or harness engineering work, feel free to star the repo or cite it:

```bibtex
@software{rebuttalflow2026,
  title  = {RebuttalFlow: An External Research Workflow Orchestration Framework},
  author = {Zhoujun Ye},
  year   = {2026},
  url    = {https://github.com/Zhoujun-Ye/RebuttalFlow}
}
```

<div align="center">
  <sub>If you find RebuttalFlow helpful for your next NeurIPS / ICLR / ICML rebuttal, consider giving it a ⭐ on GitHub!</sub>
</div>
