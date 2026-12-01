# RebuttalFlow CLI Guide

R1 and R3 can cite the same result yet say opposite things after a late correction. Choose only as much state as you need: check an annotated comparison, manage linked letters across chats, or run controlled experiments. None of these starting points publishes a response.

| Start here | First command | What to inspect |
| --- | --- | --- |
| Tier 1: verify an existing table | `rebuttal draft evidence-audit` with the three inputs below | The exact comparison, failed conditions and missing evidence; no workspace needed. |
| Tier 2: continue in your own agent | `rebuttal review import-text reviews.md`, then `rebuttal setup codex --write` | The immutable quotes, proposed plan and versioned actions in `rebuttal next`. |
| Tier 3: inspect or run | `rebuttal ui --project-dir PATH --port 0`; use `workflow run` only when needed | Board, Impact & Evidence, and Review & Submit. Experiments require a separately approved protocol. |

[Install and try the three tiers](../README.md#quickstart) · [Synthetic one-command rehearsal](../examples/lightweight_workspace_demo/) · [Evaluation protocol](../examples/eval_harness/)

## Audit a draft against existing results

```sh
rebuttal draft evidence-audit --reviews reviews.yaml --results results.yaml --draft draft.yaml
```

Run this without `rebuttal init`, an account, or a model. The command reads three
local UTF-8 YAML/JSON files and writes only to stdout. See the [public case](../examples/public_evidence_audit/README.md)
for ready-to-run inputs and links to the original review and paper.

- `reviews.yaml`: `reviews` is a list of `id`, verbatim `excerpt`, and optional `source`.
- `results.yaml`: `results` is a list of tables with `id`, `source` (e.g. a paper
  table URL or run artifact), `scope`, `metric`, `unit`, and `conditions`.
  Each condition maps method names to finite numbers. Leave a value out when
  unavailable; do not fill it with zero. Keep different metrics or incompatible
  setups in separate tables.
- `draft.yaml`: paste the draft into `text: |`; add a `claims` list. Each entry
  has an `id`, verbatim draft `quote`, `review_ids`, and `checks`. A check selects
  a `result`, `method`, and `op` (`<`, `<=`, `==`, `!=`, `>=`, `>`) with either
  a `baseline` method or literal `value`. Omit `condition` to check **every imported
  condition** in the table; specify it for a scoped assertion. An empty `checks`
  list is reported as insufficient.

The Markdown table includes observations and sources (redirect stdout to save it);
global `--json` emits the same report as data. Both include SHA-256 fingerprints
of the exact inputs.
Exit `0` means all annotated checks passed and all excerpts were linked. Exit
`4` emits a report with contradictions, missing evidence, or unlinked excerpts.
Malformed input exits `2`. Treat links as proposed coverage, not proof that the
reviewer was answered. The caller supplies claim annotations, their interpretation,
numbers and provenance; this does not inspect unannotated prose, certify the
experiments, or grant publication authority.

## Use a persistent paper workspace

In your private paper directory, import a complete local review document, headed `# R1`, `# R2`, etc. No account is needed. Reimport a changed version to create another snapshot; the original quotes stay in history.

```sh
rebuttal review import-text reviews.md
rebuttal setup codex                  # preview the snippet and skill path
rebuttal setup codex --write          # or claude / cursor
rebuttal --json status
rebuttal next
```

Setup targets this directory and this installation, not a global profile. On a configuration conflict, merge the printed snippet yourself. The thin skill contains instructions, not state: the CLI, Controller and MCP server can be used without it. Open the project in your chosen client, propose quote-bound issues and strategies, inspect them, then confirm as the author:

```sh
rebuttal --dry-run plan confirm --all-proposed --actor human:author --reason "Checked scope"
rebuttal plan confirm --all-proposed --actor human:author --reason "Checked scope"
```

Pin the reviewed versions with `--file` instead when another editor is active. MCP cannot perform this confirmation. `rebuttal next` orders blockers, decisions, stale corrections, executable work and finally local export. `rebuttal digest` groups progress by reviewer.

## Use existing results and manuscript edits

In an initialized project, keep your existing experiment runner and editor. Once
issues exist, a typical local session is:

```sh
rebuttal --json project show
rebuttal --dry-run project migrate
rebuttal project migrate
rebuttal --json strategy list
rebuttal plan confirm --file plan.json --actor human:alice --reason "Checked quotes and scope"
rebuttal evidence import --file scaling.csv --issue R1-W1 --issue R3-W1 --actor alice --environment-note slurm
rebuttal manuscript sync M1 --issue R1-W1 --summary "Qualified Table 2 on Overleaf" --actor alice
rebuttal --json impact evidence E001
rebuttal --json stale
```

Use the actual IDs from your project. A batch file contains only the reviewed
IDs and versions, e.g. `{"issues":{"R1-W1":1},"clusters":{"CL1":1},"strategies":{"S1":1}}`.
Stale versions reject the **entire** batch (exit 3). Migration is optional; it
never confirms legacy plans. Use `cluster propose` or `strategy propose --file ...`
for new proposals. With `manuscript sync --base HEAD`, Git captures the tracked
changes under the configured paper root instead of a manual note; add `--result REF`
for a committed range. Neither mode compiles a PDF.

Imported UTF-8 CSV, JSON or Markdown is archived with its exact byte hash.
For an explicit source judgment, `evidence import --claim-impacts mapping.json`
accepts e.g. `{"C001":"refutes"}`; the claim must exist. No verdict is inferred
from a negative number. To pivot, propose a replacement with
`supersedes_strategy_id`, then `adapt propose --file ...` referencing the predecessor,
its version, the evidence, claim impacts, verdict and replacement. The Controller
binds the impact report if its ID is omitted. `adapt confirm ID --expected-version V
--actor human:alice --reason "..."` records the decision and switches strategies
in one event. A routine supporting result needs no pivot. These commands neither
launch jobs nor publish responses.

## Audit and export replies

```sh
rebuttal --json stale
rebuttal audit
rebuttal export --output letters-v1
```

Strict export rechecks the workspace. A stale letter or cross-reviewer drift returns exit 4; a changed export does not overwrite a prior directory. Revise every affected reviewer, then rerun. On success the output contains clean Markdown per reviewer with character and whitespace-delimited word counts in the command summary. `--allow-stale` permits a deliberate working copy for stale findings, not other failed checks or publication. It never creates an approval.

`rebuttal ui --project-dir PATH --port 0` prints the loopback address. Use Board to check the pinned plan, Impact & Evidence to inspect source types, diffs and Gate 2, and Review & Submit to check exact draft hashes and export locally. Close the server with Ctrl-C. Gate 3 signing remains outside the browser. For live paper work check the invitation and permissions; never use Public Comment as a fallback.

## Respond to an author-visible OpenReview forum

From a **personal macOS terminal**, install the OpenReview reader
(`python -m pip install -e '.[openreview]'`) and prepare your CLI of choice:

- **Codex**: Run `codex login` and sign in with your ChatGPT account.
- **Claude Code**: Install a current native Claude Code CLI (`claude` on PATH).
  In the same terminal, set exactly one of `CLAUDE_CODE_OAUTH_TOKEN` (from
  [`claude setup-token`](https://code.claude.com/docs/en/authentication#generate-a-long-lived-token), using your subscription)
  or `ANTHROPIC_API_KEY` (Anthropic API billing). A normal interactive Claude
  login alone isn't used: the worker runs with a fresh home and no user settings.
  Keep the credential out of project files, command arguments, and chat.

Choose a **new directory outside Git**; this is where private material will stay.

```sh
rebuttal --project-dir "$HOME/rebuttal-private/my-paper" review codex \
  'https://openreview.net/forum?id=YOUR_FORUM_ID#discussion' --actor human:YOUR_NAME

# Alternatively, use Claude Code (choose another directory if you already used Codex).
rebuttal --project-dir "$HOME/rebuttal-private/my-paper-claude" review claude \
  'https://openreview.net/forum?id=YOUR_FORUM_ID#discussion' --actor human:YOUR_NAME
```

1. Sign in to OpenReview at the terminal prompt (including MFA when requested).
   The harness reads only what your account can see. It archives the forum locally,
   then closes the session. No exporting reviews or pasting credentials into chat.
   Use `--review-invitation ID` for a nonstandard official review invitation.
2. Inspect the exact official-review prose selected for external processing.
   Confirm **only if your venue and confidentiality obligations permit it**.
   Ratings, reviewer signatures, restricted/unknown fields, discussion, and historical
   rebuttals are not forwarded. Free text itself can still be identifying.
3. The selected agent proposes quote-anchored issues and experiment designs. After your confirmation,
   separate Author and Critic sessions draft and check one letter per reviewer, with
   at most one revision each (at most `1 + 4 × reviewers` worker dispatches).
   These are **designs, not results**: no paper repository, GPU job, LaTeX or PDF is used.
4. Verify the proposed invitation, visibility and character limit when unambiguous.
   Otherwise the letters and critiques remain available: verify `openreview.targets`
   and venue rules in `.rebuttal/config.yaml` (see the approval section below), then
   rerun the same command. A missing or expired rebuttal invitation is **not** replaced
   with a fabricated route for a historical paper. `Public_Comment` is neither
   suggested nor accepted as a rebuttal target, even if configured manually.
5. Review each exact payload before its **local submission dry-run**. Tickets from
   this workspace cannot be used with `submit --live`. This preflight checks the
   archived rules and binding; it is not confirmation that the server would accept a post.

Rerun with the same directory, forum and agent to use the pinned snapshot and completed
handoffs. Use a new private directory and review the disclosure again to process updated
reviews or switch agents. Drafts are in
`.rebuttal/drafts/`, Critic reports in `.rebuttal/audits/`, and the quoted issues
and designs are available with `issue list` / `issue show`. Use `preview` after a
passing audit to see the exact text. Keep the workspace and any redirected output
private. Adding the **global** `--dry-run` before either review command only prints a plan:
it does not sign in, send data, create a directory or run a model.

## Run an external agent rehearsal

<a id="run-a-codex-rehearsal"></a>

```sh
rebuttal demo codex
# Or, with Claude Code credentials set as described above:
rebuttal demo claude
```

After installing the package (`python -m pip install -e .`), this command works outside the checkout.
It uses the same 23 **fictional questions** as the offline example, not its designs, role scripts, scores
or answers. Prerequisites: macOS with `sandbox-exec`, Python 3.11+, Git, and
the selected authenticated CLI. Codex uses ChatGPT quota with high reasoning.
Claude Code uses its default model in a tool-free session and consumes subscription
quota or incurs API charges depending on the credential supplied. No OpenReview login is needed.
Launch from a normal terminal: if a parent sandbox prevents creating the experiment sandbox, the
command stops before starting any model session.

The agent proposes bounded CPU experiments before seeing results. The harness locks each protocol, runs
the generated Python in an OS sandbox, checks the measured grid, and sends evidence to separate
Author and Critic sessions. Each reviewer gets at most one revision; rejection is not turned into
acceptance. Allow up to 16 worker dispatches (1 planner, up to 3 implementations, 3 authors and up to 9
review/revision calls), with no automatic retries on worker failure. No GPU or TeX is used.

The command prints the new workspace path. To keep it somewhere specific, use
`rebuttal --project-dir /path/to/NEW-directory demo codex`; existing directories are never reused.
Inspect `deliverables/` for the designs, measured evidence, reviews, final letters, preview and three
dry-run payloads. Dispatch inputs, raw answers and logs remain in `.rebuttal/dispatches/`, and original
metrics in `.rebuttal/runs/`, including on failure. Designs, numbers and verdicts can differ between runs.

The synthetic fixture exercises the normal gates with explicitly labeled test attestations. **It cannot
publish**: there is no live option and the Publisher rejects these approvals for live use. The final
step is the same preflight as `submit --dry-run`. In contrast, `rebuttal --dry-run demo codex`
or `rebuttal --dry-run demo claude` just
describes the workflow without calls, subprocesses, or writes.

## Run the offline example

For the complete text-only workflow, see [examples/rebuttal_demo](../examples/rebuttal_demo/README.md).
It starts with fictional reviews, runs ten seeded CPU experiments, revises three replies
through Author/Critic handoffs, and ends with verified submission dry-runs. It needs
neither a manuscript nor an OpenReview account.

Install on Python 3.11+ using `python -m pip install -e '.[dev]'` in a virtual environment. The following exercises the installed CLI with five synthetic issues in a new temporary project, including a deliberately failing audit and its correction:

```sh
python tests/integration/test_phase1_cli.py "$(mktemp -d)"
```

## Drive a project

Run these commands from the paper directory, or put `--project-dir PATH` before the subcommand. Use global `--json` for machine-readable output. Global `--dry-run` previews changes without persisting them; it does not contact OpenReview.

**Author-visible reviews, directly from the forum link.** Install `python -m pip install -e '.[openreview]'`. In a private project directory outside a shared Git repository, run:

```sh
rebuttal init  # once per project
rebuttal review sync 'https://openreview.net/forum?id=YOUR_FORUM_ID#discussion'
rebuttal workflow run  # use workflow resume if already started
```

Sign in to your own OpenReview account **in your personal terminal**, including MFA if prompted by the official SDK. The sync command reads the full forum visible to that account, reports the official review and discussion counts, and archives the raw notes and invitations automatically. No export, copy/paste, browser cookies or API token setup is needed. It cannot see unreleased reviews or give your account extra permissions. Repeat `review sync` to check for changes; use `--review-invitation ID` for a nonstandard official review invitation. A successful sync reporting zero reviews is not proof that no reviews exist.

Only this interactive command authenticates the reader; the workflow, external workers and Publisher never receive the login session. Credentials are not cached; each new sync asks you to sign in. Never enter them in an agent chat. Use a trusted installation and keep the workspace private: the raw reviews themselves are intentionally persisted.

1. `rebuttal init`, then `rebuttal review fetch --local forum.json`. Supply a complete forum, not a patch: see [reviews.json](../tests/fixtures/golden_rebuttal/reviews.json). For public OpenReview v2 reads, install the optional `openreview` extra, set `openreview.forum_id` in the workspace config, and omit `--local`. A nonstandard official review invitation can be selected with `--review-invitation`. Inspect `venue_suggestion` before copying verified rules to `venue`.
2. Inspect `rebuttal review diff` and `rebuttal review show NOTE_ID`. Use `review diff --flag-affected` or `review fetch --flag-affected` to flag affected issues. Past snapshots are never replaced.
3. Import an external [triage proposal](../tests/fixtures/golden_rebuttal/triage.yaml) using `rebuttal issue triage --file triage.yaml --actor agent:planner --reason 'Review intake'`. Bind it to the current snapshot ID. Each item has a reviewer signature, note ID, literal quote, interpretation and route: `clarification`, `writing` (including theory), or `empirical`. New issues start at version 1; revisions must carry the current `expected_version`.
4. After checking the source and strategy, a person runs `rebuttal issue confirm ID --expected-version 1 --actor human:NAME --reason 'Checked source and route'`. This records local human attestation, not authenticated identity.
5. `rebuttal --json draft generate` exports the read-only author context. Register an external [draft proposal](../tests/fixtures/golden_rebuttal/draft.json) with `rebuttal draft generate --file draft.json --expected-version 0 --actor agent:author --reason 'Initial response'`. Use one stable block per reviewer or `general`. Supply current versions of every added, retained or removed issue. Updates also require the current block version, returned in the author context.
6. `rebuttal audit` (alias `draft audit`) writes Markdown and JSON findings. Exit 4 means at least one rule failed. Revise and re-register the draft, then rerun the audit. `rebuttal --json preview` rechecks current inputs and exports the exact registered text for human review; redirect stdout to save the bundle.

Standalone Phase 1 projects retain their original file-based citation checks. Once a task, paper or research workflow is registered, a hand-written `evidence.json` is not a valid source: the event log, run archives and metric hashes must agree. Character limits count Unicode code points. Anonymity scanning does not replace human review.

## Run a local experiment

Phase 2 runs on POSIX with Git. Configure `paths.code_root` to point at the root of the experiment repository. `code.repository: "."` selects that root. CPU-only, manual handoff and zero GPU-hours are the defaults. No coding agent is embedded in RebuttalFlow.

1. Run `rebuttal task create ISSUE --actor human:NAME --reason 'Design experiment'`. Edit the generated draft in `.rebuttal/tasks/ID/task_spec.yaml`, or supply a complete draft with `--file spec.yaml` at creation. `task validate ID` is read-only. Use `task show ID` to obtain the current version before each mutation.
2. Run `rebuttal task approve ID --expected-version N --actor human:NAME --reason 'Checked protocol and budget'`. Approval resolves the base commit and seals the scientific fields and edit policy. To change an approved protocol after a guard failure, use `task revise ID --file next.yaml` with the next protocol version, actor, version and a reason explaining the impact. Reapproval is mandatory.
3. Run `task dispatch ID` with version, actor and reason. Manual mode exports a context and isolated worktree; it does not claim to have implemented an experiment. To select a subprocess worker, set `agents.roles.coding` or `agents.roles.repair` to `codex`, `claude_code` or `mock`. Configure its name or absolute path under `agents.binaries` and explicitly list it in `agents.allowed_binaries`. `agent list` checks executable availability, not authentication. A mock executable receives the context JSON path as its only argument.
4. Run `task run ID` with version, actor and reason. A Python entrypoint uses the harness interpreter; other entrypoints must be executable files. The experiment receives `REBUTTAL_METRICS_PATH`, `REBUTTAL_ARTIFACT_DIR`, `REBUTTAL_SEED` (first declared seed) and `CUDA_VISIBLE_DEVICES`. Use the protocol for additional within-run seed handling. For GPUs, configure allowed IDs, memory margin and both project and task hour budgets. Busy tasks remain in FIFO order: use `--wait-seconds N` for bounded polling, or resubmit that queued task later. There is no background daemon. `task stop ID` cancels a queued task or requests process-group termination by the running controller.
5. Add `--with-repair` to permit at most the approved number of repair dispatches for recognized engineering errors. OOM, negative metrics and guard violations do not trigger repair. `rebuttal digest` writes Markdown and JSON under `.rebuttal/reports/`. A successful process exit is not evidence or claim validation.

Each run and dispatch has its own archive; code patches, logs and failed attempts are retained. Worker environments use a temporary home and TMPDIR. Only the selected agent's dedicated API key (`CODEX_API_KEY` or `ANTHROPIC_API_KEY`) may pass through, subject to `agents.scrub_prefixes`; experiments receive neither. Worktrees and post-run path checks are not an OS security sandbox. Use trusted local executables and repositories; run hostile code under a separate OS identity without credentials or access to the harness state.

The tests in `tests/integration/test_experiment_cli.py` exercise the full CLI using real subprocesses, temporary Git repositories and fake GPUs without model calls.

## Advance a rebuttal to local preview

For a reply letter without a revised manuscript, start with `rebuttal workflow run --response-only` (optionally `--local forum.json`). Resume normally. No LaTeX or placeholder PDF is needed. Describe proposed changes as future work rather than registered paper edits. Experiment, evidence, critique and approval checks still apply. A previously registered build is never ignored.

From an initialized project, run `rebuttal --json workflow run --local forum.json`. Each invocation advances to a human gate (exit 5), a failed check (exit 4), or the local preview (exit 0). Inspect `workflow status`, perform the indicated action with the reported version, then use `workflow resume`. A single workflow owns one project. Repair dispatches require opting in with `--with-repair` when starting it.

Triage and author workers receive a bounded context and an output schema in a scratch directory, not the paper repository. In manual mode place `proposal.json` at the indicated path. Each coding task still uses its own Git worktree. Confirmed strategies route to a reply, manuscript edit, explicit limitation, imported evidence or local task. An analysis or experiment can use existing evidence instead of launching a job. Local work shared across a cluster has one task draft; edit its scientific protocol before human approval. Adverse or inconclusive claim mappings pause for Gate 2; routine support without conflict does not. Projects without confirmed strategies retain legacy routing. A resumed workflow reconciles committed records rather than restarting a run or reimporting its proposal. If an external worker's outcome is unknown, the harness asks for inspection rather than silently relaunching it.

**Measurements.** Write a JSON object with an `observations` array to `REBUTTAL_METRICS_PATH`. Each row describes one member of the approved baseline, variable and seed product. For example:

```json
{"observations":[{"baseline":"reference","variable":"toy_scaling","seed":7,"precision":"fp64","fixed_variables":["batch=1"],"protocol_deviation":null,"metrics":{"gain":-0.25}}]}
```

`evidence validate TASK` includes all attempts at that protocol, including failed runs. Incomplete, duplicate, nonfinite, incomparable or untraceable observations are rejected. Precision, fixed variables and deviations are reported by the experiment, not independently measured. Valid sets yield descriptive tables only (sample SD; NA for a singleton). Validation checks archived metrics against the run event and verifies the archived code patch. Legacy runs without a metrics hash, or with a dirty worktree and no recorded patch hash, remain available for inspection but cannot establish provenance retroactively. Rebuilding snapshots does not re-certify them. `evidence verify E001` attests to a validated result; `claim register --file claim.json` proposes a mapping; `claim confirm C001` attests to that mapping. Neither a successful run nor a validated result establishes claim support by itself. Evidence and claim mutations use `--expected-version`, `--actor` and `--reason` for human decisions.

**Paper and response.** Configure `paths.paper_root` and `paths.main_tex`. `paper compile` builds the committed Git revision in scratch space using `latexmk` with shell escape disabled; `--diff-base REV` also archives a `latexdiff` PDF. The build directory contains the final PDF, AUX and log. Register each response with its actual `pdf_hash`, explicit `claim_ids` and `evidence_ids` (including contrary evidence). For an unanswered empirical question, include the literal `no_evidence_reason` in the response instead of asserting a result. The audit checks the registered mappings, compiled labels and PDF hash; it does not extract or scientifically adjudicate arbitrary natural-language claims. `workflow resume` ends at human preview, never publication.

Run `pytest tests/integration/test_golden_workflow.py tests/fault_injection/test_phase3_recovery.py` for the offline five-issue acceptance and crash/invalid-metrics scenarios. No real model, GPU, TeX installation or network access is required for these tests.

## Review and approve one response

Run `rebuttal draft review BLOCK --start-version N --max-rounds 3` from local preview.
The external Critic checks the registered text against the original reviews, issue mappings, evidence and paper; the external Author revises when requested. Re-run the same command after a manual handoff. Each reviewed version has its own dispatch and structured report under `audits/`; the final audit includes the history. A Critic verdict is advice, not permission to publish or a substitute for deterministic checks.

Before approval, a human verifies the venue character limit and configures the exact note route per reviewer in `.rebuttal/config.yaml`. Use the invitation in the current forum archive and the venue's actual visibility groups. Example for the **offline fixture only**:

```yaml
openreview:
  forum_id: paper01
  targets:
    general:
      note_type: Rebuttal
      invitation: Example/2026/-/Rebuttal
      content_field: rebuttal
      signatures: [Example/Authors]
      readers: [Example]
      writers: [Example/Authors]
```

```sh
rebuttal approval create --block general --actor human:NAME --reason "Reviewed text, PDF and audience"
rebuttal --json submit --approval APPROVAL_ID --dry-run
```

One approval binds one note edit, its exact UTF-8 text (including whitespace), routing, and the SHA-256 of the compiled PDF if present. The PDF identifies the reviewed paper; the operation posts a note, **not a paper upload**. Dry-run is the default, reads no secret, consumes no approval and never opens a connection. Approval lifetime defaults to 60 minutes. Re-registering a draft, updating research inputs or fetching a changed snapshot conservatively invalidates outstanding approvals.

**Deployment boundary.** Use a trusted Publisher installation outside the agent-writable workspace, a separate OS identity or container, and protect the event log from untrusted writers. A named local actor and a file lock do not authenticate an OS user. Never export a write token in an agent shell or put it in project files.

Only `submit --live` starts the separate writer. It discards inherited secrets, displays the sealed material on a terminal, and requires the human to type the full approval ID. On macOS the process can retrieve the bearer token from the dedicated user's Keychain item (service `org.rebuttalflow.publisher`). Alternatively, run `python -I -m rebuttalflow.cli.publish_cmd PROJECT_DIR APPROVAL_ID` in an independently provisioned human-only environment with `OPENREVIEW_PUBLISHER_TOKEN`. **That module is a live entry point, not a preview.** The workflow never invokes it.

A confirmed request reserves the approval in the log **before** the single HTTPS POST. A timeout, unusable receipt or crash after reservation blocks further sends for the block; inspect `approvals/` and reconcile with the platform manually. There is no automatic retry. `rebuttal review poll --local forum.json` (or an anonymous public poll) reports new, edited and deleted discussion note IDs since the last snapshot; it does not start a daemon.

Offline acceptance: `pytest tests/integration/test_phase4.py tests/fault_injection/test_publication_recovery.py tests/unit/test_publisher.py`. No production posting is part of the test suite.
