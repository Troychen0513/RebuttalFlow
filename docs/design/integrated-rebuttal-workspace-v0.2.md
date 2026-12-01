# RebuttalFlow: An Integrated Rebuttal Workspace
## Product and Engineering Development Plan

**Status:** Proposed next-stage development plan  
**Scope:** Evolve the existing RebuttalFlow project into an integrated, project-centric workspace for producing stronger rebuttals and stronger paper revisions.  
**Implementation principle:** Preserve the existing File-First Harness and deterministic control plane. Improve the product model, workflow continuity, and user experience around them; do not rewrite the core.

---

# 1. Executive Summary

RebuttalFlow should evolve from an external rebuttal workflow orchestrator into an **Integrated Rebuttal Workspace**.

Its purpose is not merely to generate a response letter, nor to prove that an Agent followed a protocol. Its purpose is to help researchers turn reviewer feedback into a stronger paper and a stronger rebuttal through one coordinated workflow.

The product promise:

> **From Reviews to a Stronger Paper.**  
> An integrated workspace for understanding reviewer feedback, planning research actions, executing experiments, revising manuscripts, and crafting evidence-backed rebuttals.

The central product outcome is:

- Researchers understand what each reviewer is really asking.
- Related concerns across reviewers are connected rather than handled independently.
- Each concern is translated into an explicit response strategy and, where needed, research tasks.
- Experiments, analysis, manuscript changes, and response drafts share one project context.
- New evidence can change the response strategy and trigger downstream work.
- Researchers can see what is complete, what is blocked, and what still needs their judgment.
- The final response and revised manuscript are consistent and ready for human approval.

Codex, Claude Code, and other coding agents remain the execution workers. RebuttalFlow supplies the persistent project model, workflow coordination, domain-specific interfaces, and deterministic controls.

**The product must not require users to abandon Codex or learn a new agent runtime.** It should make their existing agents more useful by giving them a shared, persistent rebuttal project to work within.

## 1.1 The positioning hierarchy

| Layer | What it means |
|---|---|
| User outcome | A stronger rebuttal and a stronger revised paper |
| Product value | One integrated workspace for the entire rebuttal process |
| Core workflow | Reviews → Issues → Strategies → Tasks → Experiments → Evidence → Manuscript & Responses → Approval |
| Technical foundation | File-First state, Controller, Orchestrator, external Agent adapters, validators, audit and publisher |

Do not lead the product story with Event Sourcing, Protocol Hashes, Agent Adapters, or Publisher isolation. These are implementation mechanisms. Lead with the work researchers need to complete.

## 1.2 What RebuttalFlow is not

- Not another general-purpose coding agent.
- Not merely a prompt or Skill that generates response letters.
- Not a replacement for OpenReview, Overleaf, Git, or experiment-tracking systems.
- Not an autonomous scientific authority that decides whether a claim is true.
- Not a requirement to use a particular LLM or coding agent.
- Not a general-purpose research platform in the next release.

Rebuttal is the first focused workflow. The underlying architecture may later support other research workflows, but the immediate product should remain Rebuttal-first.

---

# 2. Product Motivation: Why Does a Workspace Need to Exist?

## 2.1 The real workflow is fragmented

A serious rebuttal is not a single writing task. It often involves a sequence of interdependent research activities:

1. Read reviewer comments and understand the underlying concerns.
2. Compare concerns with the current manuscript and existing results.
3. Decide whether to clarify, analyze, run a new experiment, revise a claim, or acknowledge a limitation.
4. Coordinate experiments and analysis.
5. Interpret new results, including negative or inconclusive results.
6. Update the manuscript.
7. Write reviewer-specific responses.
8. Check consistency, venue constraints, and final submission content.

Today, these activities are often spread across OpenReview, PDF/LaTeX, Codex or Claude Code, Git, terminals, notebooks, CSV files, experiment trackers, and documents.

The main product problem is not that these tools cannot perform their individual jobs. It is that the researcher must manually coordinate the relationships between them.

Examples:

- One experiment may answer questions from multiple reviewers.
- Two apparently different reviewer comments may express the same underlying concern.
- A result may invalidate an earlier response strategy.
- A manuscript edit may need to be reflected in multiple reviewer responses.
- A response may cite a result that is incomplete, outdated, or no longer matches the current manuscript.
- A new review snapshot may change which tasks are still relevant.

A chat session is a poor primary container for this work because the project spans many tasks, artifacts, agents, and days.

## 2.2 The missing abstraction is the Rebuttal Project

RebuttalFlow should be **Project-centric rather than Conversation-centric**.

The primary object is a persistent Rebuttal Project representing one paper's response cycle.

A project contains:

- Review snapshots
- Reviewer concerns and atomic issues
- Issue clusters
- Response strategies
- Research tasks
- Experiment protocols
- Agent dispatches
- Runs and artifacts
- Evidence
- Scientific claims
- Manuscript revisions
- Response drafts
- Audits
- Human decisions and approvals

The workspace makes the relationships visible and actionable.

## 2.3 Why not just Codex + Skill?

Codex + Skill is a valid way to perform many individual tasks. RebuttalFlow must not claim that an LLM cannot do those tasks.

The product distinction is that a Skill is usually an instruction package invoked within an agent session. RebuttalFlow is a persistent, domain-specific project environment that coordinates work across sessions, agents, and tools.

| Dimension | Codex + Skill alone | RebuttalFlow |
|---|---|---|
| Main unit of work | Conversation or task | Persistent Rebuttal Project |
| Reviewer issue tracking | Agent-maintained files or ad hoc context | Structured issues, versions, links, lifecycle |
| Cross-reviewer relationships | Must be inferred and maintained | Explicit clusters and shared tasks |
| Strategy-to-execution connection | Prompt and file conventions | Typed response strategies and linked tasks |
| Experiment execution | Agent's scripts and tools | Existing controlled runner, worktrees, budgets, run archive |
| Result-to-response linkage | Manual or agent-maintained | Explicit Evidence / Claim / Response mappings |
| Manuscript-response consistency | Requires user coordination | Project-level checks and audit |
| Continuity | Depends on session and files | Durable state and resumable workflow |
| Visibility | Conversation history | Project overview and work queues |
| Agent choice | Agent-specific | External agent adapters and manual handoff |

A sufficiently sophisticated Skill plus custom scripts could recreate much of this. That is not a reason to avoid building RebuttalFlow: it is evidence that researchers otherwise have to assemble and maintain their own domain-specific workflow infrastructure.

The value proposition is **less coordination overhead, fewer disconnected artifacts, better continuity, and a clearer path from reviewer concern to completed research and final response**.

---

# 3. Product Principles

These principles should guide every product and engineering decision.

## P1. Project-centric, not chat-centric

A conversation is an interaction surface. It is not the source of truth for project progress.

## P2. Every reviewer concern must have a visible disposition

An issue should not disappear because an Agent wrote a plausible paragraph. It should have an explicit status and disposition, such as:

- Answered using existing manuscript evidence
- Clarified through writing
- Addressed by new analysis
- Addressed by a new experiment
- Partially addressed
- Acknowledged as a limitation
- Not addressed, with an explicit reason

## P3. Research work and response writing are coupled

A task, run, result, manuscript change, and response block should be linkable. A new result may trigger a strategy revision; a revised claim may trigger an audit of related responses.

## P4. Human judgment is placed at consequential decision points

Humans should not have to approve every file write. They should be asked to decide things that require scholarly judgment:

- Is this the right interpretation of the reviewer?
- Is this response strategy scientifically appropriate?
- Is this experimental protocol acceptable?
- Does the result justify the claim?
- Is the final response ready to submit?

## P5. Agents are replaceable workers

Codex, Claude Code, and other agents should be adapters behind a stable contract. RebuttalFlow owns project state and workflow policy, not model-specific reasoning.

## P6. Automation should reduce work, not create ceremony

The UI should expose the next useful action. Advanced JSON/YAML and CLI controls remain available, but ordinary users should not need to manually manage hashes, event logs, or state files.

## P7. Engineering verification is not scientific validation

A valid run archive proves provenance and completeness under recorded conditions. It does not prove that the experimental design is fair, the metric is appropriate, or a scientific claim is true. These require separate checks and human judgment.

## P8. Preserve negative and inconclusive outcomes

A failed or negative experiment is part of the research history. It should inform the response strategy rather than be hidden or silently discarded.

---

# 4. Product Model and Information Architecture

The workspace should be organized around a single paper project.

## 4.1 Proposed top-level navigation

1. **Overview** — project status, progress, blockers, next actions.
2. **Reviews** — raw reviews, reviewer threads, issue extraction, clusters.
3. **Issues & Strategies** — concern-level reasoning, response decisions, linked tasks.
4. **Research** — tasks, protocols, agent dispatches, runs, results, evidence.
5. **Manuscript** — paper files, diffs, builds, claims, tables and figures.
6. **Responses** — reviewer-specific response blocks and general response.
7. **Audit & Submit** — coverage, evidence, consistency, venue constraints, approvals.

This is a proposed information architecture, not a requirement to build a large custom desktop application immediately. A lightweight local web UI or CLI-generated workspace view is sufficient for the first iteration.

## 4.2 Project overview

The Overview should answer five questions without requiring the user to inspect logs:

- How many reviewer issues exist?
- How many are unresolved, blocked, or completed?
- Which research tasks are running or waiting?
- Which issues lack a response strategy or evidence?
- What is the next action requiring the researcher?

Suggested sections:

- Project identity: paper title, venue, rebuttal deadline, OpenReview forum.
- Progress summary: issues, tasks, runs, response blocks.
- Reviewer issue board: grouped by reviewer and cluster.
- Research task queue: planned, approved, running, blocked, completed.
- Recent activity: review updates, agent dispatches, run completions, audits.
- Next actions: confirm triage, approve protocol, inspect result, revise response, approve final.

Do not turn the overview into a generic analytics dashboard. Every displayed metric should help the researcher decide what to do next.

## 4.3 Issue workspace

Each Issue detail view should contain:

- Original reviewer quote, with source reviewer and note ID.
- Agent interpretation of the underlying concern.
- Relevant manuscript locations and existing evidence.
- Related issues and shared cluster.
- Current response strategy and its rationale.
- Linked research tasks and evidence.
- Response block and its current status.
- Human decisions and revision history.

The original quote must remain immutable and visible. Agent interpretations must never be confused with reviewer text.

## 4.4 Research workspace

The Research view should present the lifecycle of each task:

`Proposed → Needs Approval → Approved → Dispatched → Running → Results Available → Evidence Review → Completed`

The view should make it easy to inspect:

- Objective and linked issues
- Hypothesis and acceptance criteria
- Baselines, variables, metrics and seeds
- Protocol version and approval status
- Agent dispatch and code diff
- Run status, logs and metrics
- Evidence completeness and interpretation
- Whether results are usable in a response

Reuse the existing CLI and file-backed state. Do not duplicate business logic in a frontend.

## 4.5 Manuscript and Responses workspace

The researcher should be able to move between:

- Current manuscript and relevant source locations
- Proposed manuscript changes and Git diff
- Compiled PDF and labels
- Claims affected by a change
- Response blocks that refer to those claims
- Evidence supporting or contradicting each response

The key user task is not merely editing Markdown. It is keeping the revised paper and response letter aligned.

---

# 5. Target End-to-End Workflow

The workflow should be a stateful project process with explicit loops, not a rigid one-way pipeline.

```mermaid
flowchart TD
    A[Import / Sync Reviews] --> B[Extract Atomic Issues]
    B --> C[Cluster Related Concerns]
    C --> D[Human Confirm Triage]
    D --> E[Inspect Paper and Existing Evidence]
    E --> F[Generate Response Strategy]
    F --> G{What is needed?}
    G -->|Clarification / Writing| H[Draft Manuscript or Response]
    G -->|Analysis| I[Create Analysis Task]
    G -->|New Experiment| J[Create Experiment Task]
    G -->|Limitation| K[Prepare Qualified Response]
    I --> L[Execute and Review Results]
    J --> L
    L --> M[Interpret Evidence]
    M --> N{Does evidence answer concern?}
    N -->|No / Inconclusive| F
    N -->|Yes| O[Update Claim and Manuscript]
    H --> P[Update Response Block]
    K --> P
    O --> P
    P --> Q[Author / Critic Review]
    Q --> R{Issues remain?}
    R -->|Yes| F
    R -->|No| S[Coverage and Consistency Audit]
    S --> T[Human Approval]
    T --> U[Submission Preview / Publisher]
```

Important workflow properties:

- One Task may address multiple Issues.
- One Issue may require multiple Tasks.
- One Evidence object may support multiple Claims and response blocks.
- A new review snapshot may flag affected issues without overwriting history.
- A changed result may invalidate dependent drafts or audits.
- A revised manuscript may require response blocks to be rechecked.
- The workflow should pause for human decisions, then resume from durable state.
- A failed or inconclusive task should return to strategy planning rather than automatically being described as a successful response.

---

# 6. Mapping the Product Vision to the Existing RebuttalFlow Architecture

The existing architecture is a strong foundation. The next phase should extend its domain model and presentation layer, not replace it.

## 6.1 Existing components to preserve

| Existing component | Keep / evolve | Role in the workspace |
|---|---|---|
| `models/` | Keep and extend | Typed project entities and contracts |
| `state/` | Keep | File-First persistence, event log, snapshots |
| `controller/` | Keep and extend | Sole authority for state mutations |
| `outer_loop/ingestion` | Keep | OpenReview and local review ingestion |
| `outer_loop/triage` | Evolve | Issues, clusters, disposition and strategies |
| `inner_loop/` | Keep and evolve | Tasks, protocols, execution and evidence |
| `adapters/` | Keep | Codex / Claude Code / Mock / Manual |
| `orchestrator/` | Evolve | Project-level workflow and dependency management |
| `publisher/` | Keep | Separate, gated publication boundary |
| `cli/` | Evolve | User-facing commands and agent interface |
| `mcp/` | Add when useful | Structured tools for external agents |
| Studio / website | Evolve | Project workspace and workflow visibility |

## 6.2 Domain model changes

The current models already contain ReviewSnapshot, Issue, TaskSpec, RunManifest, Evidence, Claim, ResponseBlock and Approval concepts. The next step is to make the relationships and lifecycle explicit.

### Add or formalize `RebuttalProject`

A project-level manifest should identify:

- `project_id`
- `paper_title`
- `venue`
- `forum_id`
- `deadline`
- `paper_root`
- `code_root`
- current review snapshot
- active workflow ID
- project configuration version

The existing workspace directory remains the physical project boundary. Avoid introducing a database as the new source of truth.

### Formalize `IssueCluster`

A cluster represents a shared underlying concern across one or more reviewers.

Fields:

- `cluster_id`
- `title`
- `summary`
- `issue_ids`
- `shared_context`
- `status`
- `created_at`
- `updated_at`

Clustering must not erase issue identity or original reviewer quotes.

### Add `ResponseStrategy`

This is a key missing product-level object. It makes the reasoning between an issue and its downstream work explicit.

Suggested fields:

- `strategy_id`
- `issue_ids`
- `strategy_type`: `clarification | writing | analysis | experiment | limitation | mixed`
- `rationale`
- `existing_evidence_refs`
- `required_actions`
- `expected_outcome`
- `risks_or_caveats`
- `status`
- `version`
- `human_decision`

The strategy is a proposal. An Agent may draft it, but consequential choices should be reviewable and confirmable by a human.

### Formalize `ManuscriptChange`

A manuscript change should be traceable to the issue or claim that motivated it.

Suggested fields:

- `change_id`
- `issue_ids`
- `claim_ids`
- `base_commit`
- `result_commit`
- `changed_paths`
- `diff_ref`
- `build_id`
- `status`

A full document-versioning system is not required. Git remains the source for source-code history; RebuttalFlow records the relevant relationship and audit metadata.

### Strengthen `ResponseBlock`

A response block should explicitly reference:

- reviewer / response target
- issue IDs addressed
- strategy IDs
- claim IDs
- evidence IDs
- manuscript change IDs
- no-evidence or limitation rationale where applicable
- current text and version
- audit status

### Add dependency / invalidation metadata

The system should know which downstream artifacts may be stale when an upstream object changes.

Examples:

- New review snapshot → affected issues flagged.
- Protocol revision → prior runs remain historical; new evidence must use the new protocol version.
- Evidence update → linked claims and response blocks require re-audit.
- Manuscript change → affected PDF build and response consistency checks become stale.
- Response text change → previous approval invalidated.

Do not build a general-purpose workflow graph engine prematurely. Start with explicit typed relationships and deterministic invalidation rules for the core entities.

## 6.3 Proposed project directory evolution

Preserve the current `.rebuttal/` contract. Extend it only where needed.

```text
.rebuttal/
├── config.yaml
├── project.json                  # project-level metadata
├── raw_reviews/
├── state/
│   ├── events.jsonl
│   ├── projects.json
│   ├── issues.json
│   ├── clusters.json             # new
│   ├── strategies.json           # new
│   ├── tasks.json
│   ├── runs.json
│   ├── evidence.json
│   ├── claims.json
│   ├── manuscript_changes.json   # new
│   ├── responses.json
│   └── approvals.json
├── issues/
├── clusters/                     # new, human-readable detail
├── strategies/                   # new, strategy proposals and decisions
├── tasks/
├── dispatches/
├── runs/
├── evidence/
├── claims/
├── manuscript/
│   ├── changes/                  # new, change manifests / diff references
│   └── builds/
├── drafts/
├── audits/
├── approvals/
├── reports/
└── workspace/                    # optional generated UI / view metadata
```

The directory layout is illustrative. Before adding files, compare them with the current implementation and avoid duplicating existing persisted models.

---

# 7. Agent Interaction: Make RebuttalFlow Useful Inside Codex

A core adoption requirement is that users can remain in their preferred coding-agent environment.

## 7.1 The desired experience

A researcher opens the paper repository in Codex and says:

> Start the rebuttal workflow for this paper.

The agent should be able to:

1. Detect or initialize a RebuttalFlow project.
2. Read the current project status.
3. Identify the next action.
4. Ask for human judgment when required.
5. Dispatch work through RebuttalFlow.
6. Read structured results and evidence.
7. Update drafts through controlled interfaces.
8. Report what changed and what remains unresolved.

The user should not need to paste the entire review and project history into every new conversation.

## 7.2 Interface roles

| Interface | Purpose |
|---|---|
| CLI | Human operations, scripting, diagnostics, initialization |
| Codex / Claude Skill | Discover RebuttalFlow and guide agent interaction |
| MCP | Expose structured project operations to compatible agents |
| Workspace UI | Show project state, issues, tasks, evidence, manuscript and responses |
| External Agent Adapter | Dispatch coding/reasoning workers under configured constraints |

The Skill must remain thin. It should explain how to discover the project, inspect status, choose a valid action, and call the CLI/MCP interface. It must not become the owner of workflow state or duplicate business rules.

## 7.3 Initial agent tool contract

Prioritize a small, stable set of operations:

- `project_status`
- `project_next_actions`
- `list_issues`
- `get_issue_context`
- `propose_triage`
- `propose_response_strategy`
- `list_tasks`
- `create_task_proposal`
- `get_task_context`
- `submit_experiment_result`
- `list_evidence`
- `get_evidence_context`
- `propose_response_update`
- `run_audit`

Separate read operations from mutation proposals. Mutations should include expected versions and actor/reason metadata where applicable. The Controller remains the only writer of canonical project state.

Do not expose arbitrary state-file editing as the normal agent interface.

---

# 8. Workspace UI: Build the Smallest Useful Surface

The existing Studio/browser demo is a starting point, but the target should be a persistent project workspace rather than a one-time pipeline canvas.

## 8.1 Recommended MVP layout

A lightweight local web UI can use:

- Left navigation: Overview, Reviews, Issues, Research, Manuscript, Responses, Audit.
- Main panel: selected project's current work.
- Context panel: original reviewer quote, linked paper context, task/evidence links.
- Activity panel: recent events and agent actions.

The UI should be a read model over the existing project state. All mutations go through CLI/API/controller operations.

## 8.2 MVP screens

### Screen A — Overview

Show:
- project progress
- issue status counts
- tasks requiring attention
- active runs
- missing strategies / evidence / response blocks
- recent events
- next action

### Screen B — Reviews & Issues

Show:
- reviewers and their comments
- atomic issues with exact source quotes
- cluster relationships
- triage status
- response disposition

Allow:
- inspect issue
- merge/split cluster proposal
- confirm or correct interpretation
- open linked manuscript location

### Screen C — Strategy

For each issue or cluster, show:
- reviewer concern
- current paper evidence
- candidate strategies
- why a strategy is recommended
- expected work and cost
- related tasks
- human confirmation

### Screen D — Research Tasks

Show:
- task queue
- protocol and approval status
- assigned agent
- run progress
- logs and metrics
- evidence completeness
- blocked reasons

### Screen E — Manuscript & Responses

Show:
- current paper build and Git revision
- relevant diffs
- claims affected
- reviewer response blocks
- evidence and manuscript-change links
- stale/inconsistent indicators

### Screen F — Audit & Submit

Show:
- issue coverage
- unresolved concerns
- evidence and claim links
- manuscript/response consistency
- venue limits and formatting
- Critic findings
- approval state
- final submission preview

## 8.3 UI implementation constraints

- Do not move business logic into frontend components.
- Do not introduce a second persistence layer.
- Do not build a cloud multi-user service for the first release.
- Keep the workspace local-first and compatible with the existing File-First project.
- Reuse existing Studio components where practical.
- Provide a useful CLI-only path for users who prefer terminals.
- Treat the UI as an interface to the project, not the project itself.

---

# 9. Development Roadmap

The roadmap is intentionally incremental. Each phase should deliver a user-visible improvement and preserve the existing working functionality.

## Phase W0 — Product and workflow contract

**Goal:** Agree on what the workspace means before implementing new abstractions.

Deliverables:

- Product positioning and target user definition.
- One canonical end-to-end user journey.
- Entity relationship diagram.
- Issue and strategy lifecycle definitions.
- Workspace information architecture.
- Acceptance scenarios and test fixtures.
- Mapping from existing models/commands to proposed concepts.

Tasks:

1. Audit current repository implementation against README and architecture docs.
2. Mark each feature as implemented, partial, planned, or obsolete.
3. Identify whether any existing object already represents a proposed new entity.
4. Define state transitions and mutation ownership.
5. Define the minimal user journey for a paper with multiple reviewers and shared experiments.
6. Write golden fixture data with at least three reviewers, overlapping concerns, writing-only issues, analysis tasks, and empirical tasks.

Acceptance criteria:

- Every reviewer issue has a defined lifecycle and disposition.
- Shared tasks can link to multiple issues.
- Response strategies can link to existing evidence or proposed tasks.
- The project overview can be derived from canonical state.
- No duplicate source of truth is introduced.

## Phase W1 — Project-centric domain model

**Goal:** Make the project, issue relationships, and response strategies first-class.

Deliverables:

- Project manifest / model.
- IssueCluster model and controller.
- ResponseStrategy model and controller.
- Explicit relationship validation.
- Migration / compatibility plan for existing workspaces.
- CLI commands for listing and inspecting project entities.

Tasks:

1. Add models only where the existing schema does not already cover the concept.
2. Add controller methods for create, update, confirm, supersede, and link/unlink operations.
3. Use expected-version checks for mutable entities.
4. Record all canonical changes in the event log.
5. Add deterministic state rebuild support for new entities.
6. Add migration tests from existing workspace fixtures.
7. Add relationship integrity checks (no dangling issue/task/evidence references).

Acceptance criteria:

- A project can represent multiple reviewers and their issues.
- Issues can be grouped without losing original reviewer provenance.
- A strategy can address one or more issues.
- One task can address multiple issues.
- A strategy can be revised without deleting its history.
- Existing project data remains readable or can be migrated deterministically.

## Phase W2 — Strategy-to-Task workflow

**Goal:** Make the system help researchers decide what work should actually be done.

Deliverables:

- Strategy proposal generation interface.
- Strategy types and disposition.
- Strategy review / human confirmation.
- Task proposal generation from a confirmed strategy.
- Explicit strategy-task-issue links.
- Next-action calculation.

Tasks:

1. Build a structured context package from the original quote, issue interpretation, paper context, existing claims and evidence.
2. Ask an external Agent to propose one or more strategies.
3. Require each strategy to state its rationale, expected outcome, assumptions, risks, and required actions.
4. Support strategies that use existing evidence and do not require new experiments.
5. Support clarification, writing, analysis, experiment, limitation, and mixed strategies.
6. Convert confirmed actions into TaskSpec proposals.
7. Detect when multiple issues can share one task.
8. Estimate resource/time cost where grounded data is available; do not invent estimates.
9. Present the proposed plan for human confirmation.
10. Record why a strategy was selected, rejected, or superseded.

Acceptance criteria:

- The workflow does not default every issue to a new experiment.
- A reviewer issue can be resolved through existing evidence or clarification.
- Shared concerns can produce a shared task.
- A strategy cannot silently claim completion without its required actions/disposition.
- The next-action view identifies missing decisions and blocked dependencies.

## Phase W3 — Persistent workspace MVP

**Goal:** Give researchers a single place to understand and operate the project.

Deliverables:

- Local project workspace UI.
- Overview screen.
- Reviews & Issues screen.
- Strategy screen.
- Research Tasks screen.
- Event/activity view.
- Deep links from UI to source files and CLI commands.

Tasks:

1. Build read-only views first from canonical project state.
2. Add controlled mutation actions only after read views are stable.
3. Reuse the existing Studio/browser infrastructure where possible.
4. Show original reviewer quotes beside Agent interpretations.
5. Show relationships among issue, strategy, task, run, evidence and response.
6. Add clear blocked, stale, needs-review, and completed states.
7. Add an activity timeline from events.jsonl.
8. Add a "Next action" panel that links directly to the relevant decision or artifact.
9. Keep all user data local by default.

Acceptance criteria:

- A researcher can understand the current state of a project without reading raw JSON/YAML.
- A researcher can locate any reviewer issue and see its linked tasks and responses.
- The UI never displays a stale draft or evidence item as current without a visible status.
- UI actions go through the Controller.
- CLI-only operation remains fully supported.

## Phase W4 — Research-to-Manuscript-to-Response integration

**Goal:** Make research results and manuscript changes flow naturally into response generation.

Deliverables:

- ManuscriptChange model or equivalent relationship.
- Claim-to-manuscript-location links.
- Response blocks with explicit issue, strategy, claim, evidence and manuscript references.
- Staleness / invalidation rules.
- Response generation context builder.
- Cross-reviewer consistency audit.

Tasks:

1. Associate claims with manuscript sections, tables, figures, equations or source paths where possible.
2. Record relevant Git commits and diffs for manuscript changes.
3. Link each response block to the issues it addresses.
4. Link response statements to evidence and manuscript changes where appropriate.
5. Include contrary, incomplete, and inconclusive evidence in the response context.
6. Generate reviewer-specific responses from the complete project context, not isolated prompts.
7. Detect unresolved issues and response blocks that have no disposition.
8. Detect stale response blocks after linked evidence or manuscript changes.
9. Detect conflicting statements across reviewer responses.
10. Check that the response describes actual completed work accurately.
11. Keep scientific support judgments separate from deterministic provenance checks.

Acceptance criteria:

- A response block can be traced to its reviewer concern and chosen strategy.
- Experimental statements can be traced to relevant evidence and runs.
- Manuscript changes can be linked to the concerns that motivated them.
- Updating evidence or manuscript state marks dependent artifacts for re-audit.
- The system catches missing coverage and stale links.
- The system does not claim to automatically prove scientific truth.

## Phase W5 — Integrated end-to-end orchestration

**Goal:** Make the project workflow feel like one continuous process rather than a sequence of disconnected commands.

Deliverables:

- Project-level `workflow run/resume/status`.
- Dependency-aware scheduling.
- Human approval checkpoints.
- Bounded repair and retry policy.
- Reconciliation after crashes or unknown worker outcomes.
- Project-level daily/summary report.
- End-to-end golden scenario.

Tasks:

1. Define stage transitions using existing orchestrator patterns.
2. Have the workflow identify the next eligible action from project state.
3. Dispatch an agent only when required inputs and permissions are present.
4. Pause at strategy, protocol, evidence interpretation, and final approval gates.
5. Resume from committed state without re-importing or duplicating work.
6. Ensure task completion updates issue and strategy status only through validated transitions.
7. Ensure a failed or inconclusive result routes back to strategy planning.
8. Ensure new review snapshots flag affected issues and dependent artifacts.
9. Generate a project digest summarizing completed work, blockers and next actions.
10. Add crash/fault tests across each major stage.

Acceptance criteria:

- One command can advance the project until the next human decision or blocking condition.
- Resuming does not duplicate completed runs or agent dispatches.
- The workflow can return to strategy planning after an inconclusive result.
- All major project transitions are represented in the event log.
- A complete multi-reviewer fixture reaches final preview.

## Phase W6 — Agent-native integration and distribution

**Goal:** Make RebuttalFlow easy to use from Codex and other agents without making Skill the system of record.

Deliverables:

- Thin Codex Skill / agent instructions.
- Stable CLI JSON interface.
- Minimal MCP server or adapter.
- Installation and onboarding docs.
- Example integrations for Codex and Claude Code.
- Agent capability / adapter diagnostics.

Tasks:

1. Define a versioned machine-readable CLI contract.
2. Add read-only project discovery and status commands.
3. Add structured proposal commands for triage, strategies, tasks and responses.
4. Add mutation preconditions and explicit human decision operations.
5. Add MCP tools that wrap the same Controller operations.
6. Create a thin Skill that teaches an Agent how to use the project tools.
7. Do not put workflow policy exclusively in the Skill.
8. Add an integration test using a fake agent CLI.
9. Document which data is passed to external agents and when.
10. Provide a minimal "start a rebuttal project" walkthrough.

Acceptance criteria:

- A user can invoke RebuttalFlow from Codex without manually pasting all reviews and project context.
- The agent can inspect project state and propose structured updates.
- The Controller rejects invalid or stale mutations.
- The same project can be continued with a different compatible Agent.
- Skill removal does not destroy project state or core workflow behavior.

## Phase W7 — Submission readiness and release polish

**Goal:** Deliver a coherent, safe, and understandable first Integrated Rebuttal Workspace release.

Deliverables:

- End-to-end acceptance suite.
- Onboarding and demo project.
- Workspace UI polish.
- Venue-specific checks and final preview.
- Approval and publisher integration.
- Clear feature-status documentation.
- Release checklist and upgrade/migration guidance.

Tasks:

1. Verify review ingestion and snapshot handling.
2. Verify issue coverage and strategy disposition.
3. Verify task/run/evidence provenance.
4. Verify manuscript build and response links.
5. Verify reviewer-specific and cross-reviewer audits.
6. Verify character limits and venue configuration.
7. Verify approval invalidation after any relevant content change.
8. Verify publication remains behind explicit human authorization.
9. Prepare a realistic sample project with synthetic or public data clearly labeled.
10. Document limitations and supported platforms.

Acceptance criteria:

- A new user can complete the sample workflow without reading developer architecture docs.
- A researcher can identify all unresolved reviewer concerns.
- Every response block has a clear source of reasoning and relevant project links.
- The final preview is internally consistent and subject to human approval.
- No synthetic result is represented as a real paper result.

---

# 10. What to Build First: Prioritization

Do not implement every screen and model at once. Prioritize the features that create the strongest product difference.

## P0 — Must-have for the next milestone

1. Project-centric overview and next-action model.
2. Explicit Issue → Strategy → Task relationships.
3. Cross-reviewer issue clustering and shared tasks.
4. Strategy types that distinguish writing, analysis, experiment, clarification and limitation.
5. A coherent end-to-end workflow that can resume.
6. Response blocks linked to issues, evidence and manuscript changes.
7. A realistic demo showing the full lifecycle.

These features directly improve the user's ability to complete a rebuttal.

## P1 — Important after the first workspace milestone

1. Persistent UI for reviews, issues, research and responses.
2. Manuscript change tracking and cross-reviewer consistency.
3. Dependency-aware invalidation.
4. Codex Skill and MCP integration.
5. Project digest and task queue.
6. Better cost and progress visibility.

## P2 — Defer until usage demonstrates demand

1. Multi-user collaboration and remote hosted workspace.
2. Cloud execution and distributed GPU scheduling.
3. General-purpose Research Workflow Plugin system.
4. Sophisticated autonomous scientific diagnosis.
5. Broad integrations with every experiment tracker or writing platform.
6. Complex multi-agent negotiation and dynamic role allocation.

---

# 11. How to Demonstrate the Product Difference

A product positioning claim is not enough. RebuttalFlow should demonstrate that it improves the end-to-end experience compared with Codex + Skill.

## 11.1 Baselines

Use the same model family, paper repository, review set, compute budget, and task instructions.

- **Baseline A:** Codex with a plain prompt.
- **Baseline B:** Codex with a carefully written Rebuttal Skill.
- **Baseline C:** Codex integrated with RebuttalFlow.

Do not intentionally weaken the Skill baseline. Give it reasonable instructions and helper scripts. The comparison should be credible.

## 11.2 Scenario design

Create a realistic synthetic or public-paper case with:

- At least three reviewers.
- Overlapping reviewer concerns.
- At least one writing-only issue.
- At least one issue answerable from existing evidence.
- At least one analysis task.
- At least one new experiment task.
- An experiment with an inconclusive or negative result.
- A manuscript change that affects more than one response.
- A reviewer issue that remains partially unresolved.

Inject workflow events:

- Agent session ends and resumes.
- An experiment fails or returns incomplete output.
- A new review snapshot changes an issue.
- Evidence changes after a response draft has been written.
- A manuscript change makes a response stale.

## 11.3 Evaluation dimensions

| Dimension | Possible metric |
|---|---|
| Issue understanding | Human-rated issue interpretation accuracy |
| Issue coverage | Fraction of reviewer concerns with explicit disposition |
| Strategy quality | Human-rated appropriateness and feasibility |
| Research completion | Fraction of planned tasks completed or explicitly dispositioned |
| Evidence linkage | Fraction of experimental statements linked to relevant runs/evidence |
| Manuscript-response consistency | Number of detected contradictions or stale references |
| Workflow continuity | Duplicate work after interruption; recovery success |
| User effort | Manual coordination actions and time |
| Cost | Model tokens, compute time, and wall-clock time |
| Final quality | Blind expert rating of response quality and paper revision |

The primary outcome should be **final rebuttal and revised-paper quality**, not the number of agents, tool calls, or successfully executed scripts.

Engineering reliability metrics are secondary outcomes that explain why the integrated system performs better.

## 11.4 Important experimental caveat

A comparison on one paper is only a demonstration, not convincing evidence of general superiority.

For a stronger evaluation:

- Use multiple papers and venues where possible.
- Have independent researchers rate issue interpretation, strategy quality, response quality, and paper changes.
- Blind the raters to the system condition.
- Report cost and time, not only quality.
- Include cases where RebuttalFlow adds overhead or does not improve the result.
- Separate improvements due to better workflow organization from improvements due to a different model or prompt.

---

# 12. Demo Design: Show a Complete Rebuttal, Not a Feature Tour

The public demo should tell one coherent story.

Suggested demo title:

**From Reviewer Feedback to a Stronger Paper: A Complete Rebuttal Workflow**

## Demo scenario

A fictional paper receives three reviewer reports.

- Reviewer 1 questions robustness.
- Reviewer 2 requests a missing baseline.
- Reviewer 3 questions statistical reliability.

Two comments overlap and can be answered by a shared experiment. Another can be answered using existing results. One experiment produces an inconclusive outcome.

## Demo sequence

1. Import the reviews.
2. Show atomic issues and cross-reviewer clusters.
3. Confirm the interpretations.
4. Generate response strategies.
5. Show that some issues need no new experiment.
6. Create one shared task for overlapping concerns.
7. Dispatch a coding agent to implement the experiment.
8. Execute runs and inspect results.
9. Show an inconclusive result and revise the strategy.
10. Update the manuscript and its claims.
11. Generate reviewer-specific responses from the complete project context.
12. Run coverage, evidence and consistency audits.
13. Preview the final response and manuscript changes.

The key moment should be:

**A new research result changes the response strategy, and the entire project reflects that change.**

This demonstrates that RebuttalFlow is not just a collection of agent calls. It is a connected project workflow.

---

# 13. Product and Documentation Changes

The README should be rewritten around the user problem and end-to-end workflow.

## Suggested README structure

1. One-line promise: From Reviews to a Stronger Paper.
2. The problem: rebuttal work is fragmented across reviews, agents, experiments, manuscripts and response documents.
3. What RebuttalFlow does: one project workspace for the full process.
4. A complete workflow diagram.
5. A realistic end-to-end case study.
6. How it works with Codex / Claude Code.
7. What is deterministic and what still requires human judgment.
8. Quickstart.
9. Current status and roadmap.
10. Architecture and developer documentation.

## Suggested short description

> RebuttalFlow is an integrated workspace for turning reviewer feedback into research actions, experiments, manuscript revisions, and evidence-backed rebuttals. It coordinates your existing coding agents and keeps the entire response process connected in one persistent project.

## Suggested tagline options

- From Reviews to a Stronger Paper.
- Turn Reviewer Feedback into Research Progress.
- One Workspace for the Entire Rebuttal Process.
- Plan, Execute, Revise, and Respond.

Recommended: **From Reviews to a Stronger Paper.**

---

# 14. Risks and Design Decisions

## R1. Building a large UI before validating the workflow

**Risk:** A dashboard looks integrated but does not reduce coordination work.

**Mitigation:** First make project status, issue-strategy-task relationships, and next actions correct. Build read-only views before complex interactions.

## R2. Reimplementing Codex

**Risk:** RebuttalFlow becomes another agent product and inherits the cost of maintaining a model runtime.

**Mitigation:** Keep external agents replaceable. RebuttalFlow owns the project and workflow, not the reasoning runtime.

## R3. Overengineering the generic Harness

**Risk:** The project spends time on plugin abstractions, distributed schedulers, and general-purpose workflow engines before the Rebuttal experience is excellent.

**Mitigation:** Keep Rebuttal as the only first-class workflow. Abstract only after a second workflow provides concrete evidence that the abstraction is needed.

## R4. Treating every reviewer comment as an experiment

**Risk:** The workflow becomes expensive, slow, and scientifically inappropriate.

**Mitigation:** Strategy generation must distinguish clarification, writing, existing evidence, analysis, new experiments, and limitations.

## R5. Confusing provenance with scientific validity

**Risk:** The system implies that a complete run archive proves a claim.

**Mitigation:** Separate:
- Execution validity: did the recorded process run as specified?
- Evidence completeness: are the expected observations and artifacts present?
- Scientific interpretation: what do the results support?
- Response adequacy: does the response address the reviewer fairly?

## R6. Excessive human approval gates

**Risk:** The product becomes slower than using Codex directly.

**Mitigation:** Gate consequential decisions, not every operation. Batch related decisions and make approvals proportional to risk.

## R7. Excessive setup

**Risk:** Users must configure OpenReview, Git, Python, GPUs, LaTeX, and multiple agents before seeing value.

**Mitigation:** Offer a staged experience:
- Import reviews and inspect issues first.
- Use existing results without configuring experiment execution.
- Enable external agent dispatch only when needed.
- Enable local experiment execution only for empirical tasks.
- Keep manual handoff available.

## R8. Overclaiming integration

**Risk:** Users assume RebuttalFlow edits Overleaf, understands every PDF claim, or proves scientific correctness automatically.

**Mitigation:** Document exactly which integrations are read-only, which are local, which are proposed, and which require human confirmation.

---

# 15. Engineering Rules for the Next Development Cycle

1. Preserve the current File-First architecture and event log as the source of truth.
2. Do not introduce a second authoritative database.
3. All canonical mutations go through the Controller.
4. Keep external agent adapters independent of domain state writes.
5. Version all new schemas.
6. Provide deterministic migrations for existing workspaces.
7. Add event replay and fault tests for every new stateful entity.
8. Keep frontend code as a read model and interaction layer.
9. Use structured JSON contracts for Agent proposals.
10. Treat agent output as untrusted proposal data.
11. Keep original reviewer text immutable.
12. Keep failed and negative experiment records.
13. Use explicit invalidation rules for stale downstream artifacts.
14. Do not automatically claim that a result supports a scientific claim.
15. Maintain CLI-only access to every essential workflow operation.
16. Ensure the demo and docs accurately distinguish implemented features from planned features.

---

# 16. First 30-Day Implementation Plan

This is a suggested order for a small team or a single primary developer using coding agents.

## Week 1 — Repository audit and product contract

- Audit actual code against README, architecture, and roadmap.
- Draw the current entity relationship diagram.
- Define Issue, Cluster, Strategy, Task, Evidence, Claim, ManuscriptChange, ResponseBlock relationships.
- Define lifecycle and invalidation rules.
- Create a realistic multi-reviewer golden fixture.
- Finalize the workspace navigation and Overview wireframe.

**Deliverable:** Product contract and implementation gap report.

## Week 2 — Project-centric workflow

- Implement missing Project / Cluster / Strategy models.
- Add Controller operations and event types.
- Add relationship integrity validation.
- Add migration tests.
- Add CLI commands for project status, issue clusters, and strategy proposals.
- Implement next-action calculation.

**Deliverable:** A project can represent multiple reviewers, shared concerns, strategies and linked tasks without relying on chat history.

## Week 3 — Strategy-to-research integration

- Build issue and paper context packages.
- Generate structured strategy proposals through external agents.
- Support writing, clarification, existing-evidence, analysis, experiment and limitation strategies.
- Convert confirmed strategies into TaskSpec proposals.
- Support one task addressing multiple issues.
- Add strategy and task status views to the existing Studio or a minimal local UI.

**Deliverable:** A reviewer concern can be followed from original quote to a confirmed strategy and one or more research tasks.

## Week 4 — End-to-end demo and evaluation

- Connect task completion and evidence review back to strategies and issues.
- Connect response blocks to issues, evidence and manuscript changes.
- Add stale-artifact and coverage checks.
- Build the complete synthetic demo.
- Run Codex + Skill versus Codex + RebuttalFlow on the same scenario.
- Record user effort, completion, quality, cost and failure handling.
- Rewrite README around the product motivation.

**Deliverable:** A credible end-to-end product demonstration and an initial comparison showing where the workspace adds value.

The four-week plan is a prioritization proposal, not a guarantee of implementation time. If the current code already contains a capability, reuse it rather than reimplementing it.

---

# 17. Definition of Done: What Should the First Integrated Workspace Release Prove?

A release should not be considered successful merely because all modules exist.

It should demonstrate one complete user outcome.

Given a paper with multiple reviewer comments:

1. The user imports or syncs reviews once.
2. RebuttalFlow extracts and organizes issues without losing original reviewer provenance.
3. Related issues can be connected and addressed by shared tasks.
4. The system proposes different strategies depending on the nature of each concern.
5. The user can approve the strategy and the required research plan.
6. Existing agents can execute the work through the harness.
7. Results are linked back to the issues and claims they address.
8. Inconclusive results can trigger a strategy revision.
9. Manuscript changes and reviewer responses remain connected.
10. The system identifies unresolved concerns, missing evidence, and stale or inconsistent responses.
11. The user can inspect the complete project and approve the final deliverables.
12. The project can be resumed after an interruption without losing its history.

The user should be able to answer, at any point:

- What did each reviewer ask?
- What did we decide to do?
- Why did we choose that strategy?
- What work has actually been completed?
- What did the results show?
- What changed in the paper?
- How does the final response address the concern?
- What remains unresolved?

If RebuttalFlow can answer these questions in one coherent workspace, it has delivered something meaningfully different from a Skill.

---

# 18. Final Strategic Recommendation

The next stage should not be "add more Harness features."

It should be:

> **Turn the existing Harness into the execution foundation of a project-centric Integrated Rebuttal Workspace.**

Keep the existing architecture. Change the product center of gravity.

The most important development sequence is:

1. **Project model:** make the paper's rebuttal cycle the primary unit of work.
2. **Issue and strategy model:** connect reviewer concerns to explicit response decisions.
3. **Research integration:** connect strategies to tasks, experiments and evidence.
4. **Manuscript-response integration:** connect results to paper changes and reviewer-specific responses.
5. **Workspace experience:** make progress, dependencies, blockers and next actions visible.
6. **Agent-native access:** let Codex and Claude operate the project through stable CLI/MCP contracts.
7. **Evaluation:** demonstrate that the integrated workflow improves final response quality and reduces coordination overhead compared with Codex + Skill alone.

The core product message is simple:

**Researchers should not have to manage a rebuttal as dozens of disconnected conversations, scripts, experiments, and documents. RebuttalFlow should make the entire process one coherent project—from reviewer feedback to a stronger paper.**
