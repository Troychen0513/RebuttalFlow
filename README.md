<h1 align="center"><img src="docs/assets/readme-cover.svg" width="100%" alt="RebuttalFlow"></h1>

<p align="center"><strong>Every rebuttal claim should have a paper trail.</strong><br>
Turn reviewer comments into tracked issues, link replies to evidence, and keep authors in control of what gets submitted.</p>

<p align="center">
  <a href="https://zhoujun-ye.github.io/RebuttalFlow/"><strong>Explore the interactive Studio ↗</strong></a> ·
  <a href="#quickstart">Run the offline demo</a> ·
  <a href="docs/cli-guide.md">CLI guide</a> ·
  <a href="README.zh-CN.md" lang="zh-CN">简体中文</a>
</p>

## 🧭 How it works

1. **Triage the review.** Keep the original quote. Decide whether it needs a citation, a paper edit, or a new experiment.
2. **Test the claim.** Lock the protocol before running. Keep failed runs as well as successes, check the measurements, and record which conclusions they support.
3. **Review the reply.** The Author drafts; the Critic checks for omissions and overclaims. A reviewed draft is still local: submission needs a valid route and separate human approval for that exact content.

[![Full workflow: confirmed issues branch into clarification, writing, or experiments. Validated evidence feeds the reply before human approval.](docs/assets/rebuttalflow-architecture.png)](docs/assets/rebuttalflow-architecture.png)

**External agents propose; the controller records.** RebuttalFlow doesn't embed an LLM. Protocols, runs, drafts, and approvals live in `.rebuttal/`; an append-only log lets the Python Controller rebuild state after an interruption. [Architecture](docs/development/architecture.md) · [State model](docs/development/data-models-and-state.md)

<a name="quickstart"></a>

## ▶️ Quickstart

From the repository root on macOS or Linux, with **Python 3.11+** and **Git**:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .

DEMO="$(mktemp -d)"
python examples/rebuttal_demo/run.py --output "$DEMO"
```

After installation the demo runs offline with scripted agents. No API key, GPU, TeX, or OpenReview account is needed. **Nothing is posted.**

Open `$DEMO/deliverables/` for the replies and their evidence trail, or [read a finished reply](examples/rebuttal_demo/reference/R1-final.md) without installing. [Full walkthrough →](examples/rebuttal_demo/README.md)

## 🛠 Choose a workflow

| I want to… | Start here |
| --- | --- |
| Try the workflow in a browser | [Interactive Studio](https://zhoujun-ye.github.io/RebuttalFlow/) · [Run the Studio locally](website/bridge/README.md) |
| Check a draft against existing results | [Public evidence audit](examples/public_evidence_audit/README.md): see a supported claim, a counterexample, and a missing comparison. No model call. |
| Rehearse with an external agent | [Agent rehearsal](docs/cli-guide.md#run-an-external-agent-rehearsal): use a supported CLI adapter and inspect the dry-run. |
| Respond to my own OpenReview forum | [Author workflow](docs/cli-guide.md#respond-to-an-author-visible-openreview-forum): review excerpts before sharing them. Experiments are proposed, not run; the workflow ends at local submission preflight. |

<a name="roadmap"></a>

## 📍 Project status

**Available:** review triage, experiment execution, evidence checks, resumable workflows, and approval and publication controls. **Planned:** MCP adapter. Offline acceptance uses fixtures and mock transports; a dry-run is not a live OpenReview receipt. [Implementation roadmap →](docs/development/implementation-roadmap.md)

[Developer guide](docs/README.md) · [Project rules](AGENTS.md) · [Verification and fault tests](docs/development/verification-and-testing.md) · [Studio development](website/README.md) · [MIT license](LICENSE)

**Contributors:** [@Yodeesy](https://github.com/Yodeesy) contributed fixes for evidence validation after a repair, stop polling, agent input handling, and anonymous reviewer salutations in [PR #1](https://github.com/Zhoujun-Ye/RebuttalFlow/pull/1).

<details>
<summary><strong>Cite RebuttalFlow (BibTeX)</strong></summary>

```bibtex
@software{rebuttalflow2026,
  title  = {RebuttalFlow: An External Research Workflow Orchestration Framework},
  author = {Zhoujun Ye},
  year   = {2026},
  url    = {https://github.com/Zhoujun-Ye/RebuttalFlow}
}
```

</details>
