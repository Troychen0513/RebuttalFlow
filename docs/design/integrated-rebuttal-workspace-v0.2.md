# RebuttalFlow: A Lightweight, Agent-Native Rebuttal Workspace
## Product and Engineering Development Plan (v0.2)

**Status:** W0–W5 implemented and tested locally. The five-minute onboarding goal and real-model comparisons remain unmeasured; there was no deployment or live submission.  
**Scope:** Evolve RebuttalFlow into a lightweight, zero-friction, project-centric Rebuttal Workspace that plugs directly into the tools researchers already use (Codex, Claude Code, Cursor, Overleaf, remote GPU clusters) while preserving the deterministic File-First Harness underneath.  
**Implementation principle:** Preserve the existing File-First state kernel, Controller authority, 8 Golden Invariants, and Layer 0–5 DAG. Reduce user-facing ceremony, collapse cognitive overhead, and put real-world researcher adoption first.

---

# 1. Executive Summary

RebuttalFlow should evolve from an engineering-heavy workflow harness into a **Lightweight, Agent-Native Rebuttal Workspace**.

Its goal is simple: **make real researchers actually want to use it during a stressful 7-day conference rebuttal.**

To earn real adoption and community impact, RebuttalFlow must not ask researchers to abandon Codex/Claude Code, migrate off Overleaf, or move experiments off their lab Slurm clusters into a heavy 7-tab web app. Instead, it should act as the **persistent project brain and deterministic guardrail layer** sitting quietly inside their paper repository (`.rebuttal/`).

The product promise:

> **From Reviews to a Stronger, Consistent Paper — Without Changing How You Work.**  
> A lightweight, agent-native rebuttal workspace that tracks every reviewer concern, connects experiments and manuscript edits across reviewers, catches contradictions and negative-result drift, and plugs straight into Codex and Claude Code.

## 1.1 The positioning hierarchy

| Layer | What it means |
|---|---|
| **User hook (why try it in 5 min)** | Catch cross-reviewer contradictions, unsupported numbers, missed concerns, and stale drafts automatically |
| **User outcome** | A stronger rebuttal and a consistent revised paper with less manual coordination overhead |
| **Product form** | Lightweight Agent-Native Workspace (MCP + Thin Skill + CLI + minimal 3-view local inspector) |
| **Core loop** | Reviews → Issues & Clusters → Plan (Strategy/Tasks) → Evidence & Paper Edits → Adaptive Impact Check → Replies & Sign-off |
| **Technical foundation** | File-First `.rebuttal/` state, Python Controller, deterministic impact/staleness engine, isolated adapters & publisher |

Do not lead the product story with Event Sourcing, Protocol Hashes, or 10+ domain schemas. Keep deterministic rigor invisible until it saves the researcher from a real mistake.

## 1.2 What RebuttalFlow is not

- Not another general-purpose coding agent or chat IDE.
- Not a heavy desktop/web platform that forces you to live inside a custom UI.
- Not a replacement for OpenReview, Overleaf, Git, or remote Slurm/cluster experiment runners.
- Not a bureaucratic approval system that interrupts researchers on every minor edit.
- Not an autonomous scientific authority that decides whether a claim is true.
- Not a general-purpose research platform in this release (Rebuttal-first only).

---

# 2. Product Motivation: What Actually Hurts During a 7-Day Rebuttal?

## 2.1 The real pain is high-stakes drift, not lack of a dashboard

A conference rebuttal is a **low-frequency (1–3 times/year), high-stress (5–10 days), multi-artifact sprint**. Researchers already have strong tools for individual steps: Codex/Claude Code to code and draft, Overleaf/LaTeX to edit the paper, Slurm/GPUs to run experiments, and OpenReview to read reviews.

They do **not** want another complex management portal to configure before a deadline. What they are genuinely afraid of are concrete, paper-killing failure modes:

1. **Cross-reviewer contradictions:** Updating a number or softening a claim for Reviewer 1 while forgetting that Reviewer 3 asked a related question and still sees the old claim.
2. **Negative or inconclusive results getting glossed over:** A supplementary experiment weakens or reverses an earlier hypothesis, yet an AI-drafted reply still overclaims or cites incomplete seeds.
3. **Manuscript–response drift:** Editing Table 2 or Section 4 in the paper, then submitting a rebuttal whose numbers, section labels, or claims no longer match the revised PDF.
4. **Session amnesia across days:** Working across 15+ Codex/Claude sessions, remote cluster runs, and co-author edits—constantly re-pasting reviews and losing track of which atomic questions are still unanswered.

## 2.2 Competitive landscape and RebuttalFlow's real moat

Academic rebuttal tooling has rapidly matured across three categories:

1. **Academic text-level frameworks** (e.g., `Paper2Rebuttal`, `DRPG`, `RebuttalAgent`): strong at review decomposition, literature retrieval, and persuasion planning, but mostly text-only—they do not manage real code/experiment lifecycles, negative-result pivots, or deterministic cross-artifact staleness.
2. **Lightweight Coding Agent Skills / local folders** (e.g., `awesome-rebuttal`, `RebuttalStudio`, `Review2Rebuttal`): great low-friction adoption inside Claude Code / Codex, but they rely on LLM discipline to maintain Markdown checklists and cannot deterministically compute cross-reviewer impact or enforce invalidation when evidence changes.
3. **Native Coding Agents** (Codex, Claude Code, Cursor): maximally flexible, but conversation-centric and prone to context drift across days and reviewers.

**RebuttalFlow's defensible differentiation is not "splitting reviews into issues" or "building a 7-page web UI."** It is the combination of:

1. **Zero-friction native integration** into Codex / Claude Code / Cursor via **MCP + Thin Skill** (matching the convenience of a Skill);
2. **Escape-hatch friendliness** (Bring Your Own Experiments from Slurm/CSV and Bring Your Own Manuscript Edits from Overleaf/Git—no all-or-nothing lock-in);
3. **Deterministic Adaptive Research-to-Rebuttal Loop**: when new evidence weakens, refutes, or leaves a claim inconclusive, RebuttalFlow deterministically computes every affected reviewer, claim, manuscript edit, and draft (`Cross-issue Impact Analysis`), flags stale replies (`cross_reviewer_drift`), and blocks inconsistent submissions while keeping the full negative-result history intact.

## 2.3 Why not just Codex + Skill?

| Dimension | Codex + Skill alone | RebuttalFlow (Agent-Native Workspace) |
|---|---|---|
| Adoption friction | Very low (drop in a Skill) | Equally low (install MCP + Thin Skill; works in-place in your repo) |
| Primary memory | Chat history + ad hoc Markdown | Persistent `.rebuttal/` state shared across sessions and agents |
| Cross-reviewer linkage | Relies on LLM remembering to update other drafts | Deterministic graph (`analyze_impact`) finds every affected reviewer |
| Negative/inconclusive results | Easy to gloss over or leave stale drafts behind | Explicit `claim_impact` (`weakens/refutes/inconclusive`) + automatic staleness invalidation |
| External experiments & edits | Ad hoc paste into chat | First-class BYOE (CSV/JSON/Markdown import) & BYOM (Git diff sync) + optional controlled Worktree runner |
| Submission safety | Prompt-level reminders | Deterministic coverage/consistency audit + content-hash bound final sign-off |
| Agent choice | Tied to one session/runtime | Switch freely between Codex, Claude Code, Cursor, or CLI on the same `.rebuttal/` project |

---

# 3. Product Principles (Lightweight & Adoption-First)

## P1. Zero-friction progressive adoption (3-Tier Funnel)
Never force a researcher to configure OpenReview credentials, LaTeX, GPUs, and agent sandboxes before getting value. Support three independent entry levels:

- **Tier 1 — 5-Minute Triage & Audit (Zero Lock-in):** Import reviews (OpenReview or local file) + existing results/drafts → get atomic issue breakdown, cross-reviewer clusters, and a 30-second audit catching missed questions, unsupported numbers, and cross-reviewer contradictions.
- **Tier 2 — Agent-Native Project Brain (Primary Daily Workflow):** Connect RebuttalFlow via **MCP + Thin Skill** inside Codex / Claude Code / Cursor. Keep working in your terminal/IDE; RebuttalFlow silently maintains project state, external result imports, impact previews, and staleness alerts.
- **Tier 3 — Full Controlled Execution & Sign-off (High-Stakes Empirical Rebuttals):** Turn on Protocol Lock, isolated Git Worktree execution, local runs, minimal local inspector UI, and content-hash bound publication preview/approval.

## P2. Simple user mental model (4 concepts, not 12)
Keep rich typed schemas in Python (`models/`), but expose only **4 intuitive concepts** to researchers:
1. **Issues** — immutable reviewer quotes, interpretations, cross-reviewer clusters, and final disposition.
2. **Plan** — how you will handle each issue/cluster (`clarification`, `writing`, `analysis`, `experiment`, `limitation`, `mixed`) plus any linked tasks.
3. **Evidence & Edits** — experiment results (local controlled runs OR imported external results from Slurm/CSV) and manuscript diffs.
4. **Replies & Audit** — reviewer-specific drafts, cross-reviewer consistency/staleness checks, and final sign-off.

## P3. Gate consequential decisions, not routine work (3 Natural Gates)
Too many approval gates cause users to abandon the tool before deadline. Collapse human sign-off into **3 natural checkpoints** with batch confirmation:
1. **Gate 1 — Plan Check (Batch):** Review extracted issues, clusters, and proposed strategies/tasks together in one readable summary and confirm in bulk.
2. **Gate 2 — Evidence & Pivot Check (Exception-driven):** Only interrupt when new evidence weakens/refutes a claim, an experiment is inconclusive/failed, or a change creates cross-reviewer impact requiring a strategy pivot.
3. **Gate 3 — Final Sign-off:** Content-hash bound approval of the exact response text (and revised PDF if applicable) before publication.

## P4. Escape hatches everywhere (BYOE & BYOM)
Real rebuttals happen across Slurm clusters, Colab notebooks, Overleaf, and co-author emails.
- **BYOE (Bring Your Own Experiment):** Import metrics/tables from any external run via CLI/MCP and immediately get provenance tracking, impact analysis, and drift checks.
- **BYOM (Bring Your Own Manuscript Edit):** Edit LaTeX anywhere; sync via Git diff or register changed sections/commits without requiring RebuttalFlow to own your editor.

## P5. Project-centric state, replaceable agents
Codex, Claude Code, and other agents remain replaceable workers behind stable CLI/MCP/adapter contracts. `.rebuttal/` + `events.jsonl` remain the sole File-First source of truth; Controller remains the sole state writer.

## P6. Preserve negative outcomes & separate validity layers
Strictly maintain `Execution Validity ≠ Evidence Validity ≠ Claim Support` (Golden Invariant #7). Failed, negative, and inconclusive results are first-class history that inform strategy adaptation rather than being hidden.

---

# 4. Target End-to-End Workflow (Adaptive, Non-Blocking Loop)

The workflow supports both **lightweight partial entry** (starting at reviews, existing results, or draft audit) and the **full adaptive loop**:

```mermaid
flowchart TD
    A["Import Reviews\n(OpenReview or Local File)"] --> B["Extract Issues & Cross-Reviewer Clusters\n+ Draft Initial Plan (6 Strategy Types)"]
    B --> G1{"Gate 1: Batch Plan Check\n(Confirm issues & strategy plan once)"}
    G1 --> C{"Strategy Type"}
    C -->|Clarification / Limitation| D["Link Existing Evidence or\nRecord Honest Limitation"]
    C -->|Writing| E["Edit Manuscript (Local / Overleaf)\nSync Git Diff (BYOM)"]
    C -->|Analysis / Experiment| F["Run Controlled Local Task OR\nImport External Result (BYOE)"]
    F --> I["Deterministic Cross-Issue Impact Analysis\n(Find all affected Reviewers, Claims, Edits, Drafts)"]
    I --> J{"Does evidence support plan?"}
    J -->|Supports| K["Mark Evidence Ready\nUpdate Linked Manuscript & Replies"]
    J -->|Weakens / Refutes / Inconclusive| G2{"Gate 2: Evidence & Pivot Check\n(Confirm claim impact & strategy revision)"}
    G2 -->|Pivot / Qualify Claim| L["Supersede Old Strategy (Keep History)\nMark Affected Drafts & Edits Stale"]
    G2 -->|Need Follow-up Task| F
    D --> K
    E --> M["Deterministic Staleness & Consistency Audit\n(Coverage + Evidence + Cross-Reviewer Drift)"]
    L --> K
    K --> M
    M -->|Issues / Stale Drafts Found| K
    M -->|Clean| G3{"Gate 3: Final Sign-off\n(Content-Hash Bound Approval)"}
    G3 --> P["Submission Preview / Isolated Publisher"]
```

Key properties:
- **No forced experiment creation:** Clarification, writing, existing evidence, and honest limitation are first-class paths.
- **Shared tasks by default:** Overlapping concerns across reviewers map to one shared task and propagate results back to every affected reviewer.
- **Automatic drift detection:** Any change to reviews, evidence, strategy, or manuscript deterministically flags downstream drafts and audits as `stale`.

---

# 5. Unified Lightweight Interface Plane

Rather than forcing users into a standalone app, RebuttalFlow meets researchers where they already work. All interfaces sit in **Layer 5** and share one `Controller + Read Model` contract:

| Surface | Priority | Primary User & Role |
|---|---|---|
| **MCP Server (`rebuttalflow/mcp/`)** | **P0 (First-class)** | Direct integration into Codex, Claude Code, Cursor. Exposes ~12 compact read/propose/import/audit tools. Never touches `publisher/`. |
| **Thin Agent Skill (`skills/rebuttalflow/`)** | **P0 (First-class)** | Lightweight instruction file teaching the agent to read `.rebuttal/` status, propose updates, and stop at the 3 human gates. Zero state inside Skill. |
| **CLI (`rebuttalflow/cli/` with `--json`)** | **P0 (First-class)** | 1-command onboarding (`rebuttal quickstart` / `status` / `next` / `import-result` / `audit`), scripting, batch human confirmations, and isolated `submit`. |
| **Minimal Local Inspector UI (`website/bridge/`)** | **P1 (Optional companion)** | Lightweight local 3-view companion (`Board`, `Impact & Evidence`, `Review & Submit`) for visual inspection, diff review, and sign-off. Zero second database. |
| **External Agent Adapters (`adapters/`)** | **P1 (Optional automation)** | Headless/sandboxed dispatch of Codex/Claude Code when running controlled worktree tasks in the background. |

## 5.1 Desired 60-second experience inside Codex / Claude Code

1. Researcher installs `rebuttalflow` and enables its MCP server + Thin Skill once.
2. Inside any paper repository, researcher says: *"Import our reviews from `reviews.md` and plan our rebuttal."*
3. Agent calls `project_init_or_status` → parses reviews → calls `propose_plan` (issues + clusters + strategies in one structured batch).
4. Researcher reviews one clean summary table and confirms (Gate 1).
5. Over the next 5 days, researcher runs experiments on their lab cluster (or locally), imports results (`import_external_result`), and edits LaTeX.
6. When an ablation weakens a claim, RebuttalFlow automatically reports: *"This result affects R1-Q01 and R3-Q04; R1's draft and Table 2 change are now stale (`cross_reviewer_drift`)."*
7. Before submission, `run_audit` verifies zero missed issues, zero stale citations, zero cross-reviewer contradictions, and venue length limits; researcher signs off once (Gate 3).

---

# 6. Minimal Local Inspector UI (3 Views, Not 7)

Instead of building and maintaining a sprawling 7-page web application before adoption is proven, evolve the existing `website/bridge` + Studio into a **crisp 3-view local inspector** (`rebuttal ui`) over `.rebuttal/`:

1. **View 1 — Board (Overview, Issues & Plan):**  
   At-a-glance progress, deadline, `Next Actions` queue, reviewer issues grouped by cluster (immutable original quote side-by-side with interpretation), strategy type, and batch Gate 1 confirmation.
2. **View 2 — Impact & Evidence (Research, BYOE/BYOM & Adaptive Loop):**  
   Active tasks/runs + imported external results + manuscript diffs, paired with the live **Impact Preview** showing which reviewers, claims, and drafts are affected by a new result (Gate 2 pivot confirmation).
3. **View 3 — Review & Submit (Replies, Consistency Audit & Sign-off):**  
   Side-by-side reviewer response blocks with linked evidence/edit badges, `stale` and `cross_reviewer_drift` blockers, deterministic audit report, and Gate 3 content-hash approval & dry-run preview.

All views are strict read models over `.rebuttal/` with mutations routed through the Python Controller. The full rehearsal needs no UI. MCP can handle agent proposals and audits, but human decisions remain on the CLI or the scoped Gate 1/2 inspector controls.

---

# 7. Lean Architecture & Domain Extensions

Preserve the existing Layer 0–5 architecture and `.rebuttal/` directory contract. Extend only what is strictly required for cross-reviewer coordination, adaptive feedback, and escape hatches:

- **`ProjectManifest` (`.rebuttal/project.json`)**: lightweight paper metadata (`paper_title`, `venue`, `deadline`, `forum_id`, active snapshot/stage) without duplicating `config.yaml`.
- **`IssueCluster`**: first-class cross-reviewer grouping preserving immutable `Issue.original_quote` and `source_note_id`.
- **`Issue.disposition`**: explicit resolution status (`existing_evidence | clarified | new_analysis | new_experiment | partially_addressed | limitation_acknowledged | not_addressed`).
- **`ResponseStrategy`**: typed response plan (`clarification | writing | analysis | experiment | limitation | mixed`), supporting `existing_evidence_refs`, versioned `supersedes_strategy_id` history, and batch confirmation.
- **`ManuscriptChange`**: lightweight link between issues/claims, Git commit/diff (supports BYOM sync), and `PaperBuild`.
- **`Evidence` (extended for BYOE)**: supports both controlled local `RunManifest` provenance and explicitly tagged `external_import` provenance (CSV/JSON/Markdown with source metadata), preserving `Execution ≠ Evidence ≠ Claim`.
- **`ImpactAnalysisReport` & `StrategyReevaluation`**: deterministic cross-issue impact graph (`state/impact.py`), global staleness derivation (`state/staleness.py`), and versioned strategy re-evaluation when evidence weakens/refutes a claim.

Detailed schemas, event compatibility, and migration guarantees live in [W1: Domain & State](../improvement/w1-domain-and-state.md) and [Adaptive Feedback Loop](../improvement/adaptive-feedback-loop.md).

---

# 8. Adoption-Driven Roadmap (W0 – W5)

Re-ordered to deliver real-world usability inside Codex/Claude Code **before** investing heavily in UI polish:

| Phase | Focus | Priority | Deliverable & User Value |
|---|---|---|---|
| **W0** | Product contract & code gap audit | P0 | **Done** — aligned lightweight v0.2 plan and modular improvement specs |
| **W1** | Lean project model, staleness/impact engine & BYOE/BYOM | P0 | **Done** — `ProjectManifest`, `IssueCluster`, `ResponseStrategy`, `ManuscriptChange`, `analyze_impact()`, `evaluate_staleness()`, BYOE (`evidence import`) & BYOM (`manuscript sync`), backward-compatible replay |
| **W2** | Agent-native interface | P0 | **Verified locally:** 12 stdio MCP tools, project-local setup for Codex/Claude/Cursor, optional packaged thin skill, text import, batch Gate 1, next actions and strict Markdown export. |
| **W3** | Adaptive research and cross-reviewer audit | P0 | **Verified locally:** six strategy types, shared runs, four claim effects, Gate 2 pivots, drift checks and idempotent recovery after CPU execution. |
| **W4** | Three-view inspector | P1 | **Verified in a browser:** persistent loopback project, versioned Gate 1/2 decisions, drift block, local preview and export. No Gate 3 signing or publisher endpoint. |
| **W5** | Rehearsal, evaluation kit and onboarding | P0/P1 | **Engineering acceptance passed:** [synthetic week](../../examples/lightweight_workspace_demo/) via CLI and real stdio MCP, five injected changes, strict export; [matched A/B/C coordinator and report](../../examples/eval_harness/). No real-model scores or first-time participant timings. |

Local acceptance: 282 Python tests passed; configured state/controller coverage 94.03% (minimum 90%). Ruff, mypy, seven separate bridge tests, the frontend build, and browser verification passed. Both strict golden exports produced the same three files byte for byte. See the [phase ledger](../improvement/README.md) for scope and the [offline report](../../examples/eval_harness/offline-report.md) for the measured results.

### Explicitly deferred (P2 — only build if user demand proves it)
- Multi-user hosted cloud SaaS / authentication
- Distributed cluster schedulers (Slurm job submission plugins — use BYOE import first)
- 7-screen custom web IDE / rich Overleaf editor clone
- Generic non-rebuttal workflow plugin engine

---

# 9. Proving Real Impact: Evaluation & Launch Criteria

Claims about "less fragmentation" are not enough. To build credible open-source and research impact, Phase W5 must validate two things:

## 9.1 Controlled comparison (`Codex + Strong Skill` vs. `Codex + RebuttalFlow`)
Using the same model family, paper repo, review set, and budget:
- **Baseline A:** Codex with a plain prompt.
- **Baseline B:** Codex with a well-crafted Rebuttal Skill + helper scripts (never artificially weakened).
- **Baseline C:** Codex connected to RebuttalFlow via MCP + Thin Skill.

Evaluate on multi-reviewer scenarios with injected real-world disruptions (session interruption, external result import, negative/inconclusive ablation, late manuscript edit, updated review snapshot):
1. **Primary quality:** blind expert rating of response quality, scientific honesty, and revised paper consistency.
2. **Failure prevention:** cross-reviewer contradictions caught, stale citations blocked, missed reviewer sub-questions, ungrounded claims prevented.
3. **Adoption friction (critical):** setup time, number of manual copy-paste/sync actions, total human wall-clock time, token cost—**honestly reporting where RebuttalFlow adds overhead**.

## 9.2 Adoption targets (not yet measured with first-time participants)
The release succeeds only when a researcher who has never read our architecture docs can:
1. Install and get their first actionable issue/audit report in **under 5 minutes** (Tier 1);
2. Connect Codex or Claude Code via MCP/Skill and work naturally inside their paper repo without manually editing JSON/YAML (Tier 2);
3. Import an external experiment result or local Git edit and immediately see which reviewer drafts became stale;
4. Watch a negative result cleanly trigger a strategy pivot and prevent two reviewer letters from contradicting each other;
5. Approve and preview the exact final responses with zero lock-in to the tool.

---

# 10. Risks and Mitigations

| Risk | Mitigation |
|---|---|
| **Too heavy for a 7-day deadline** | Enforce 3-tier progressive adoption, 4-concept UX, 3 batchable gates, and BYOE/BYOM escape hatches. |
| **Indistinguishable from a Markdown Skill** | Lead with deterministic cross-reviewer impact analysis, automatic staleness invalidation, and negative-result pivot—backed by transparent head-to-head evals. |
| **Over-investing in frontend UI** | Ship MCP + Thin Skill + CLI first (W2); cap local UI at 3 read-first views (W4). |
| **Forcing local execution on Slurm users** | Make external result import (BYOE) a first-class path alongside local Worktree execution. |
| **Confusing engineering provenance with scientific truth** | Keep `Execution ≠ Evidence ≠ Claim` explicit; clearly distinguish `local_controlled` vs `external_import` provenance. |

---

# 11. Engineering Guardrails (Unchanged)

Lightweight UX never relaxes core correctness:
1. Preserve `.rebuttal/` File-First state and append-only `events.jsonl` as the sole source of truth.
2. All canonical mutations go through the Python `Controller` with optimistic locking (`expected_version`).
3. Keep `models/` zero-IO and enforce the Layer 0–5 unidirectional dependency DAG (`tests/unit/test_architecture_layers.py`).
4. Never embed LLM SDKs (`openai`, `anthropic`, `langchain`, etc.); external agents remain untrusted workers.
5. Keep `mcp/` and `bridge/` strictly isolated from `publisher/`; final publication remains gated behind explicit human content-hash approval.
6. Preserve all failed, negative, and superseded records; keep original reviewer quotes immutable.
