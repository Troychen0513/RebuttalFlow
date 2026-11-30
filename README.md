# <img src="website/public/mark.svg" width="32" height="32" alt=""> RebuttalFlow

**English** · [中文](README.zh-CN.md)

**Trace a rebuttal from the reviewer’s question to the evidence behind the author’s reply.** External coding agents propose experiments and draft responses. A Python controller locks protocols, records each run and checks that the approved text is the text being submitted.

**[Try the interactive demo ↗](https://zhoujun-ye.github.io/RebuttalFlow/)** · [Run locally](#run-the-offline-demo) · [CLI guide](docs/cli-guide.md) · [Architecture](docs/01_architecture.md)

[![Workflow Studio paused at Confirm Triage, with the eight workflow nodes on the left and the reviewer questions on the right](docs/assets/workflow-studio.png)](https://zhoujun-ye.github.io/RebuttalFlow/)

*The Studio pauses here for you to confirm the reviewer’s question. At the final gate, try changing one character of an approved reply. No account required; the sandbox cannot post to OpenReview.*

## The comparison a first draft missed

> Would offsets binned into ranges beat continuous offsets even if order were irrelevant?

The first draft for reviewer R1 reported only the ordered pairs. The Critic asked for the missing control. Here is what the author had to account for in the [revised reply](examples/rebuttal_demo/reference/R1-final.md):

| Pair condition | Binned offset accuracy | Continuous offset accuracy |
| --- | ---: | ---: |
| Ordered | **82.3%** | 74.9% |
| Unordered | 73.7% | **78.0%** |

The ranking reverses. The right revision was to narrow the claim, not to argue harder for the original one. These are **offline simulated observations**, not paper results. [Read the Critic’s reviews](examples/rebuttal_demo/reference/critiques.json).

## Run the offline demo

From the repository root on macOS or Linux, with **Python 3.11+** and **Git**:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
DEMO="$(mktemp -d)"
python examples/rebuttal_demo/run.py --output "$DEMO"
```

Once installed, the demo runs without a network connection, model, GPU or manuscript. It processes 23 fictional review questions, runs 10 seeded CPU experiments and produces three replies for dry-run submission. Compare R1’s first and final drafts:

```sh
diff -u "$DEMO/deliverables/R1-v1.md" "$DEMO/deliverables/R1-final.md"
```

## Choose a workflow

| I want to… | Start here | What to expect |
| --- | --- | --- |
| Inspect the evidence behind a reply | [Offline walkthrough](examples/rebuttal_demo/README.md) | Locked protocols, per-run measurements, Critic reports and final letters you can compare locally. |
| Try a real coding agent on fictional reviews | [Codex rehearsal](docs/cli-guide.md#run-a-codex-rehearsal) | Uses a signed-in Codex CLI on macOS and consumes subscription quota. Ends in a dry-run. |
| Respond to reviews I can access as an author | [Private author workflow](docs/cli-guide.md#respond-to-an-author-visible-openreview-forum) | Read-only OpenReview sign-in. Inspect the text and confirm venue policy before sharing it with Codex. |
| Use the Studio with a private workspace | [Local bridge](website/bridge/README.md) | Runs on your own machine, not on GitHub Pages. No live submission endpoint. |

## What the harness checks

- **Execution is not evidence.** A successful process exit does not establish that the experiment followed its protocol. Failed runs and contrary observations stay in the record.
- **Evidence is not a claim.** A validated result still needs an explicit link to the claim it supports. The review, protocol, run and response are inspectable files.
- **A good draft is not permission to publish.** Critic acceptance and human approval are separate. An approval binds the exact text and destination; the [isolated Publisher](docs/cli-guide.md#review-and-approve-one-response) handles live submission separately.

For development, start with the [design document index](docs/README.md) or the [website build and deployment guide](website/README.md).
