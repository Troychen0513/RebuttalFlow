<h1 align="center"><img src="website/public/mark.svg" width="38" height="38" alt=""> RebuttalFlow</h1>

<p align="center"><strong>From reviewer comments to replies you can defend.</strong><br>
A file-first harness for academic rebuttals. Trace each reviewer question to the paper, the experiment, and the reply.</p>

<p align="center">
  <a href="https://zhoujun-ye.github.io/RebuttalFlow/"><strong>Explore the interactive Studio ↗</strong></a> ·
  <a href="#quickstart">Run the offline demo</a> ·
  <a href="docs/cli-guide.md">CLI guide</a> ·
  <a href="README.zh-CN.md" lang="zh-CN">简体中文</a>
</p>

[![Workflow diagram: reviewer questions split into clarification, writing, or experiments. Evidence and critique feed the reply; a separate human approval gates publication.](docs/assets/rebuttalflow-architecture.png)](docs/assets/rebuttalflow-architecture.png)

## 🔍 One question, two very different answers

In the offline demo, a reviewer asks: **Would the method still win if order didn't matter?** The first draft reports only the ordered case. The Critic sends it back for the missing control.

| Simulated accuracy | Bucketed offset | Continuous offset |
| :--- | ---: | ---: |
| Ordered pairs | **82.3%** | 74.9% |
| Unordered pairs | 73.7% | **78.0%** |

The ranking reverses. The [final reply](examples/rebuttal_demo/reference/R1-final.md) reports both conditions and cites the evidence (`E001`) and claim (`C001`). The [critique record](examples/rebuttal_demo/reference/critiques.json) shows why the first draft was returned. These are fixture measurements, not paper results.

## 🧭 How it works

1. **Route the question.** Keep the reviewer's exact words and source ID. After human triage, clarify from the paper, identify an edit, or request an experiment. Related questions can share a task without losing their identities.
2. **Separate execution from evidence.** Lock metrics, seeds, and budget before running in a Git worktree. Archive failures too. A clean exit does not make a result citable: check seed coverage and finite metrics, then have a human confirm what the evidence supports.
3. **Review the reply, then approve the exact text.** The Author drafts; the Critic checks for omissions and overclaims. Acceptance opens linting and a local preview. Publishing still requires a valid route and a separate, one-use approval bound to the content hash.

External agents propose; **only the Python Controller writes workflow state**. No LLM runtime is embedded. Inspect protocols, runs, and drafts in `.rebuttal/`, or rebuild snapshots from the append-only event log. [Architecture](docs/development/architecture.md) · [State model](docs/development/data-models-and-state.md)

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

| Look inside `$DEMO/deliverables/` | What to check |
| --- | --- |
| `R1-v1.md` and `R1-final.md` | Compare the two answers to R1-Q01 shown above. |
| `verification.json` | Follow each issue to its task, run, and evidence record. |
| `R1-dry-run.json` | Inspect the reply payload without submitting it. |

[Full demo walkthrough →](examples/rebuttal_demo/README.md) &nbsp; 23 fictional questions · 10 locked protocols · 3 dry-run payloads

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
