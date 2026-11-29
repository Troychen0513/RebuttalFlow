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
