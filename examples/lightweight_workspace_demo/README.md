# One synthetic rebuttal week

Three anonymous reviewers, six atomic concerns, one overlapping robustness cluster. The ordered score and shuffled counterexample are fictional, not paper results. The external process used for Critic binding is a deterministic fixture, not an LLM or an independent reviewer.

```sh
. .venv/bin/activate
python examples/lightweight_workspace_demo/run.py --via cli --output /tmp/rf-cli-week
python examples/lightweight_workspace_demo/run.py --via mcp --output /tmp/rf-mcp-week
rebuttal ui --project-dir /tmp/rf-mcp-week
```

Use empty output directories (or omit `--output` to allocate a fresh one). No network, credentials, GPU or LaTeX needed. The example configures a fictional rebuttal invitation in its own workspace. Human decisions are scripted **only for this synthetic rehearsal**; the actor/forum are blocked from live publication by the publisher.

Both paths restart a session, change one review, bind an approval to exact draft bytes, change a digit to demonstrate refused preflight, sync a later manuscript diff, and ingest a contradictory external CSV. A Gate 2 decision retains the original strategy. Updating only R1 then fails audit and export until the other reviewers are revised. The scope limitation appears in R2's letter. MCP mode uses real newline-delimited JSON-RPC; author decisions, initial ingestion and final export use the same human CLI in both modes.

Inspect `rehearsal.json`, `.rebuttal/state/events.jsonl`, the source hashes and `rebuttal-export/{R1,R2,R3}.md`. Timings describe an installed, scripted local fixture. They do not measure a new user's setup, model quality, or time saved.
