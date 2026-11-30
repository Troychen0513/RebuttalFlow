# RebuttalFlow

**An external research workflow harness for academic rebuttals.** RebuttalFlow turns reviewer comments into traceable issues, routes empirical questions to experiments with locked protocols, and checks what the resulting evidence supports before a reply is approved. It works with pluggable external agents; it does not embed an LLM runtime.

English · [简体中文](README.zh-CN.md) | [Interactive Studio](https://zhoujun-ye.github.io/RebuttalFlow/) · [Quickstart](#quickstart) · [CLI guide](docs/cli-guide.md) · [MIT license](LICENSE)

[![RebuttalFlow routes confirmed issues to clarification, writing, or experiments; validated evidence feeds the Author/Critic revision loop before human approval.](docs/assets/rebuttalflow-architecture.png)](docs/assets/rebuttalflow-architecture.pdf)

[Full-size figure (PDF)](docs/assets/rebuttalflow-architecture.pdf) · [Editable figure (Excalidraw)](docs/assets/rebuttalflow-architecture.excalidraw)

## How it works

1. **Route the issue.** Each concern keeps its original quote and source note ID. Related concerns can share a cluster without losing their individual IDs. After human confirmation, an unclear term can be answered with a citation, a writing issue can be tied to a specific edit, and a missing control can become an experimental task.
2. **Check the evidence.** Before running code in an isolated Git worktree, lock the metrics, seeds, and budget. Every run is archived, including failures. A clean exit establishes execution validity, not evidence validity: missing seeds or non-finite metrics block citation. A human then confirms how the validated evidence supports or contradicts the claim.
3. **Revise the reply.** The Author drafts against issue and evidence IDs. The Critic can return a draft for a missed question or an overbroad claim. Acceptance leads to lint checks and a local preview, **not permission to publish**. Live submission requires a separate, one-use human approval bound to the payload and a valid submission route.

External agents receive scoped context and return structured proposals. Only the Python Controller commits workflow state. Its append-only event log can rebuild snapshots after an interruption; protocols, run manifests, drafts, and approvals remain inspectable in the `.rebuttal/` workspace. See the [architecture](docs/development/architecture.md) and [state model](docs/development/data-models-and-state.md).

## Quickstart

From the repository root on macOS or Linux, install with **Python 3.11+** and **Git**:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

Then run the offline demo. It uses scripted agents, needs no API key, GPU, TeX, or OpenReview account, and never posts a reply.

```sh
DEMO="$(mktemp -d)"
python examples/rebuttal_demo/run.py --output "$DEMO"
diff -u "$DEMO/deliverables/R1-v1.md" "$DEMO/deliverables/R1-final.md"
```

**What to look for in the diff:** the first draft reports only the condition where its method wins. The simulated measurements reverse that ranking in the control condition. The Critic requests the missing comparison; the revised reply cites both conditions and narrows the claim. You can also inspect the [review record](examples/rebuttal_demo/reference/critiques.json) and [final reply](examples/rebuttal_demo/reference/R1-final.md) without running the demo.

The [full walkthrough](examples/rebuttal_demo/README.md) covers 23 fictional questions, 10 locked protocols, and three dry-run payloads. In your output directory, `deliverables/verification.json` traces issues to tasks, runs, and evidence. The measurements exercise the workflow; they are not paper results.

## Other workflows

| Goal | Start here |
| --- | --- |
| Explore without installing | Open the [Interactive Studio](https://zhoujun-ye.github.io/RebuttalFlow/) to step through triage, revision, and approval. |
| Audit a draft against existing results | Use [`rebuttal draft evidence-audit`](docs/cli-guide.md#audit-a-draft-against-existing-results). The [public example](examples/public_evidence_audit/README.md) shows supported claims, counterexamples, and gaps without a model call. |
| Rehearse with an external agent | Follow the [agent rehearsal guide](docs/cli-guide.md#run-an-external-agent-rehearsal) for the supported CLI adapters. The rehearsal ends in a dry-run. |
| Work with your own OpenReview forum | Follow the [author workflow](docs/cli-guide.md#respond-to-an-author-visible-openreview-forum). Inspect and consent to sharing the review excerpts before agent dispatch. Experiments are proposed, not executed; this workflow stops at local submission preflight. |
| Run the Studio locally | See the [local bridge guide](website/bridge/README.md). The bridge listens on loopback and does not expose live publishing. |

## Roadmap

The implemented stages cover review and response, external agents and experiments, evidence and resumable workflows, and approval and publication controls. Offline acceptance uses public fixtures and mock transports; a dry-run is not evidence of a live OpenReview post. MCP is planned, not shipped. See the [implementation roadmap](docs/development/implementation-roadmap.md) for phase boundaries.

## Development

Start with the [developer guide](docs/README.md) and [project rules](AGENTS.md). The [verification guide](docs/development/verification-and-testing.md) covers fault scenarios including interrupted writes, protocol changes, incomplete evidence, and ambiguous publication receipts. For Studio development and deployment, see the [website guide](website/README.md).

### Citation

```bibtex
@software{rebuttalflow2026,
  title  = {RebuttalFlow: An External Research Workflow Orchestration Framework},
  author = {Zhoujun Ye},
  year   = {2026},
  url    = {https://github.com/Zhoujun-Ye/RebuttalFlow}
}
```
