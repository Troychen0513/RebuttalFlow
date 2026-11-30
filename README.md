# RebuttalFlow

Trace a reviewer’s question from the original quote to the exact reply an author approves. RebuttalFlow is a file-first research harness: external coding agents propose experiments and draft responses, while a Python controller locks protocols, records runs and checks approvals.

**[Open Workflow Studio ↗](https://zhoujun-ye.github.io/RebuttalFlow/)** · [Offline quickstart](#run-the-offline-demo) · [CLI guide](docs/cli-guide.md) · [Architecture](docs/01_architecture.md)

[![Workflow Studio paused at Confirm Triage, with the eight workflow nodes on the left and the reviewer questions on the right](docs/assets/workflow-studio.png)](https://zhoujun-ye.github.io/RebuttalFlow/)

*In the Studio, check the reviewer’s quote before letting the workflow proceed. Later, change one character in an approved reply to see why the original approval no longer applies. The sandbox runs in English or Chinese, needs no account and cannot post to OpenReview.*

## Run the offline demo

From the repository root on macOS or Linux, with **Python 3.11+** and **Git**:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
DEMO="$(mktemp -d)"
python examples/rebuttal_demo/run.py --output "$DEMO"
```

Once installed, the demo runs without a network connection, model, GPU or manuscript. It processes 23 fictional review questions, runs 10 seeded CPU experiments and produces three dry-run replies. The observations are **simulated**, not paper results.

**One reply worth inspecting:** the first draft for R1 reported only the favorable comparison. The Critic requested the missing control; the [final reply](examples/rebuttal_demo/reference/R1-final.md) reports that the ranking reverses under the other condition. After running the demo, see exactly what changed:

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
