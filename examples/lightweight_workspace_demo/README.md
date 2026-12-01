# Offline response desk demo

From the repository root, with RebuttalFlow installed:

```sh
work=$(mktemp -d)
python examples/lightweight_workspace_demo/run.py --output "$work"
rebuttal --project-dir "$work" ui
```

All ratings, comments and metrics are synthetic. No agents or network providers are used.
The older `scenario.json` remains input to the separate historical evaluation study.
