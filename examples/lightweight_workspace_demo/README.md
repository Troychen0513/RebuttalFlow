# Offline response desk demo

From the repository root, with RebuttalFlow installed:

```sh
work=$(mktemp -d)
python examples/lightweight_workspace_demo/run.py --output "$work"
rebuttal --project-dir "$work" ui
```

All ratings, comments and metrics are synthetic. No agents or network providers are used.
The older `scenario.json` remains input to the separate historical evaluation study.

## Replay a changed experiment

The optional replay starts with two replies backed by the same matched comparison.
It changes the retrieval accuracy from 78.4 to 70.0, below the unchanged baseline of 72.6.
Preflight asks the author to recheck both replies. The script then simulates the author
revising the conclusion to match the new result. Run it in a fresh directory.

```sh
work=$(mktemp -d)
python examples/lightweight_workspace_demo/run.py --output "$work" --recheck
cat "$work/recheck.json"
```

Compare `before/R1.md` and `after/R1.md`, or do the same for R3. Each file shows both
the value and the conclusion that went with it. In `recheck.json`, `updated_drafts`
lists the two replies, and the two preflight reports show when export can proceed.
The common response only describes the comparison setup.
