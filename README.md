# RebuttalFlow

[中文](README.zh-CN.md) · [CLI guide](docs/cli-guide.md) · [v0.3 design](docs/design/lightweight-agent-exoskeleton-v0.3.md)

Give Codex or Claude Code a memory for your rebuttal. Change a CSV, refresh every linked response, and catch over-budget text or anonymity slips before handoff. Advisors annotate one offline HTML file; their comments come back into the same workspace.

![A public paper in the live review desk and offline annotation pack](docs/assets/review-walkthrough.gif)

[Open the Noise2Same advisor pack](website/public/review-demo.html) · [Sources and scope](examples/public_evidence_audit/README.md). The responses are illustrative, not the original authors' rebuttal.

## Try the desk first

From the repository root with Python 3.11+ and `uv`, run the following. No OpenReview account, paper, or model key is needed. Open the printed loopback URL and select R1 to see its response and bound table.

## Try the desk first

From the repository root with Python 3.11+ and `uv`, run the following. No OpenReview account, paper, or model key is needed. Open the printed loopback URL and select R1 to see its response and bound table.

```sh
uv tool install --from . rebuttalflow
demo=$(mktemp -d)
uv run --no-project --with . python examples/lightweight_workspace_demo/run.py --output "$demo"
rebuttal --project-dir "$demo" ui
```

## Start your own rebuttal

In a fresh paper directory, put your reviews in `reviews.md` with headings such as `# R1` and `# R2`. Then run:

```sh
rebuttal init reviews.md
rebuttal setup codex --write
rebuttal brief
```

The brief should list your reviewers. For Claude Code, replace `codex` with `claude`. Trust the paper directory and approve the local MCP tools when prompted.

Reopen Codex in that directory and ask: “Restore my rebuttal brief, list each reviewer’s main concerns, and prepare local drafts. Do not submit.” For a private forum use a local export; append later questions with `rebuttal review add-followup R1 note.txt` without reinitializing.

Use Markdown headings such as `# R1` and `# Reviewer 2`, or JSON records with `reviewer_id` and `raw_text`. Venue presets are editable starting budgets, not verified conference year rules. Set limits, deadline, submission date and forbidden terms in `.rebuttal/config.yaml`.

In Markdown, use top-level reviewer headings. A heading shown inside a fenced example stays in the original review text.

**The working loop.** Use the ten MCP tools to split verbatim concerns, rank shared work, investigate cited papers and save drafts. Bind local CSV or JSON data, for example `rebuttal metric bind M1 results.csv --issue R1-W1`. Write `{{metric:M1.ours_acc:.2f}}` or `{{table:M1}}` once; after an experiment changes, `rebuttal metric sync` rerenders every dependent letter and flags drift for author review.

**The handoff.** `rebuttal check` checks UTF-16 length, syntax, anonymity, coverage and consistency, not scientific truth. `share` exports a standalone HTML annotation pack; `feedback import` returns the advisor's notes. `redteam prepare` produces a whitelisted blind packet without launching an agent. `export` writes local Markdown or optional TeX source. Only a human submits.

**Development.** Python 3.11+, no embedded LLM SDK, database or Node runtime in the installed tool. Install `.[dev]`; run `pytest -q`, `ruff check .`, and `mypy src`. See [development entry](AGENTS.md) and the [offline demo](examples/lightweight_workspace_demo/README.md).

v0.2 workspaces cannot be replayed by v0.3. Keep their original directory intact and initialize a new project from the source files. The former scheduler, publisher, manuscript compiler and historical demos are available in baseline commit `856235a`, not in the current CLI.

## Citation

```bibtex
@software{rebuttalflow2026,
  title  = {RebuttalFlow: An External Research Workflow Orchestration Framework},
  author = {Zhoujun Ye},
  year   = {2026},
  url    = {https://github.com/Zhoujun-Ye/RebuttalFlow}
}
```
