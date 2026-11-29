# RebuttalFlow

RebuttalFlow is an external, file-first research harness. People and external coding agents use the same CLI; no model runtime or publishing credentials are required. Phase 1 ends with a local preview, not a submission.

## Run the offline example

Install on Python 3.11+ using `python -m pip install -e '.[dev]'` in a virtual environment. The following exercises the installed CLI with five synthetic issues in a new temporary project, including a deliberately failing audit and its correction:

```sh
python tests/integration/test_phase1_cli.py "$(mktemp -d)"
```

## Drive a project

Run these commands from the paper directory, or put `--project-dir PATH` before the subcommand. Use global `--json` for machine-readable output. Global `--dry-run` previews changes without persisting them; it does not contact OpenReview.

1. `rebuttal init`, then `rebuttal review fetch --local forum.json`. Supply a complete forum, not a patch: see [reviews.json](tests/fixtures/golden_rebuttal/reviews.json). For public OpenReview v2 reads, install the optional `openreview` extra, set `openreview.forum_id` in the workspace config, and omit `--local`. A nonstandard official review invitation can be selected with `--review-invitation`. Inspect `venue_suggestion` before copying verified rules to `venue`.
2. Inspect `rebuttal review diff` and `rebuttal review show NOTE_ID`. Use `review diff --flag-affected` or `review fetch --flag-affected` to flag affected issues. Past snapshots are never replaced.
3. Import an external [triage proposal](tests/fixtures/golden_rebuttal/triage.yaml) using `rebuttal issue triage --file triage.yaml --actor agent:planner --reason 'Review intake'`. Bind it to the current snapshot ID. Each item has a reviewer signature, note ID, literal quote, interpretation and route: `clarification`, `writing` (including theory), or `empirical`. New issues start at version 1; revisions must carry the current `expected_version`.
4. After checking the source and strategy, a person runs `rebuttal issue confirm ID --expected-version 1 --actor human:NAME --reason 'Checked source and route'`. This records local human attestation, not authenticated identity.
5. `rebuttal --json draft generate` exports the read-only author context. Register an external [draft proposal](tests/fixtures/golden_rebuttal/draft.json) with `rebuttal draft generate --file draft.json --expected-version 0 --actor agent:author --reason 'Initial response'`. Use one stable block per reviewer or `general`. Supply current versions of every added, retained or removed issue. Updates also require the current block version, returned in the author context.
6. `rebuttal audit` (alias `draft audit`) writes Markdown and JSON findings. Exit 4 means at least one rule failed. Revise and re-register the draft, then rerun the audit. `rebuttal --json preview` rechecks current inputs and exports the exact registered text for human review; redirect stdout to save the bundle.

Local evidence records are read from `.rebuttal/evidence/E###/evidence.json`; only validated records may be cited. Character limits count Unicode code points. Structural-reference checks do not establish that a numbered figure exists. Anonymity scanning does not replace human review.

## Run a local experiment

Phase 2 runs on POSIX with Git. Configure `paths.code_root` to point at the root of the experiment repository. `code.repository: "."` selects that root. CPU-only, manual handoff and zero GPU-hours are the defaults. No coding agent is embedded in RebuttalFlow.

1. Run `rebuttal task create ISSUE --actor human:NAME --reason 'Design experiment'`. Edit the generated draft in `.rebuttal/tasks/ID/task_spec.yaml`, or supply a complete draft with `--file spec.yaml` at creation. `task validate ID` is read-only. Use `task show ID` to obtain the current version before each mutation.
2. Run `rebuttal task approve ID --expected-version N --actor human:NAME --reason 'Checked protocol and budget'`. Approval resolves the base commit and seals the scientific fields and edit policy. To change an approved protocol after a guard failure, use `task revise ID --file next.yaml` with the next protocol version, actor, version and a reason explaining the impact. Reapproval is mandatory.
3. Run `task dispatch ID` with version, actor and reason. Manual mode exports a context and isolated worktree; it does not claim to have implemented an experiment. To select a subprocess worker, set `agents.roles.coding` or `agents.roles.repair` to `codex`, `claude_code` or `mock`. Configure its name or absolute path under `agents.binaries` and explicitly list it in `agents.allowed_binaries`. `agent list` checks executable availability, not authentication. A mock executable receives the context JSON path as its only argument.
4. Run `task run ID` with version, actor and reason. A Python entrypoint uses the harness interpreter; other entrypoints must be executable files. The experiment receives `REBUTTAL_METRICS_PATH`, `REBUTTAL_ARTIFACT_DIR`, `REBUTTAL_SEED` (first declared seed) and `CUDA_VISIBLE_DEVICES`. Use the protocol for additional within-run seed handling. For GPUs, configure allowed IDs, memory margin and both project and task hour budgets. Busy tasks remain in FIFO order: use `--wait-seconds N` for bounded polling, or resubmit that queued task later. There is no background daemon. `task stop ID` cancels a queued task or requests process-group termination by the running controller.
5. Add `--with-repair` to permit at most the approved number of repair dispatches for recognized engineering errors. OOM, negative metrics and guard violations do not trigger repair. `rebuttal digest` writes Markdown and JSON under `.rebuttal/reports/`. A successful process exit is not evidence or claim validation.

Each run and dispatch has its own archive; code patches, logs and failed attempts are retained. Worker environments use a temporary home and TMPDIR. Only the selected agent's dedicated API key (`CODEX_API_KEY` or `ANTHROPIC_API_KEY`) may pass through, subject to `agents.scrub_prefixes`; experiments receive neither. Worktrees and post-run path checks are not an OS security sandbox. Use trusted local executables and repositories; run hostile code under a separate OS identity without credentials or access to the harness state.

The tests in `tests/integration/test_experiment_cli.py` exercise the full CLI using real subprocesses, temporary Git repositories and fake GPUs without model calls.
