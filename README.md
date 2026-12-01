<h1 align="center"><img src="docs/assets/readme-cover.svg" width="100%" alt="RebuttalFlow"></h1>

<p align="center"><strong>Every rebuttal claim should have a paper trail.</strong><br>
Turn reviewer comments into tracked issues, link replies to evidence, and keep authors in control of what gets submitted.</p>

<p align="center">
  <a href="https://zhoujun-ye.github.io/RebuttalFlow/#studio"><strong>Try it in your browser</strong></a> ·
  <a href="https://zhoujun-ye.github.io/RebuttalFlow/">Project page</a> ·
  <a href="#quickstart">Run the offline demo</a> ·
  <a href="docs/cli-guide.md">CLI guide</a> ·
  <a href="README.zh-CN.md" lang="zh-CN">简体中文</a>
</p>

## How it works

RebuttalFlow is for authors who need to assemble a response from reviews, experiments and several rounds of edits. It doesn't decide whether your paper is right. It keeps the reviewer's words, what you tested, what happened, and the exact reply you approved together so you and your coauthors can check the reasoning.

[![Confirmed issues branch into clarification, writing, or experiments. Validated evidence feeds the reply before human approval.](docs/assets/rebuttalflow-architecture.png)](docs/assets/rebuttalflow-architecture.png)

| Stage | What the author checks | What stays on record |
| --- | --- | --- |
| **Triage the review** | Can a citation answer this? Does the text need editing, or is a control missing? | The verbatim quote and a stable **issue** ID. Grouping related questions doesn't erase their origins. |
| **Test the claim** | Agree on the comparison, metric and seeds **before** running. Check whether the result holds under the relevant conditions. | A locked **protocol** (the experiment plan), individual runs including failures, and evidence linked to the claim. |
| **Review the reply** | The Author drafts; the Critic looks for omissions and overclaims. A human checks the final text and its destination. | Draft versions, critiques, audit findings and approval for one exact version. Editing the text invalidates that approval. |

A program exiting successfully only means **it ran**. Complete measurements under the agreed protocol can be **valid evidence**. Whether those measurements **support the sentence in your reply** is a separate decision.

### Research contributions

RebuttalFlow treats rebuttal as **governed evidence production**, not just response generation. Its unit of work is a reviewer concern with a trace from the original wording to the experiments or existing evidence, the claim it supports or contradicts, and the exact reply approved by the author.

1. **Turn requests for new evidence into controlled experiments.** The workflow separates clarification and writing from empirical work. For empirical issues, it locks the protocol before execution, checks coding changes in a separate Git worktree, and retains independent run records, including failures. External coding agents propose or implement; the Python controller owns workflow state. [Protocol and execution](docs/development/experiments-and-evidence.md)
2. **Separate execution, evidence validity, and claim support.** A finished run does not validate its measurements, and valid measurements can contradict a claim. The workflow records evidence and claim mappings separately and checks whether the referenced evidence is still current. A standalone auditor also checks explicit comparisons against imported tables, returning **supported**, **contradicted**, or **insufficient** without rerunning experiments. It requires structured inputs; it does not infer or verify arbitrary prose. [Evidence validation](src/rebuttalflow/controller/evidence_ctrl.py) · [Public-table audit](examples/public_evidence_audit/)
3. **Bind human approval to the artifact being sent.** The controller checks the current review context and binds approval to the exact response and submission target, and to the compiled PDF when applicable. Editing the response invalidates the old approval; a separate publisher handles submission. This is an integrity check, not proof that the author or model drew the right scientific conclusion. [Approval and publisher design](docs/development/security-and-interfaces.md)

**How this relates to prior work.** [RebuttalAgent](https://arxiv.org/abs/2601.15715) focuses on reviewer perspective and persuasion. [DRPG](https://aclanthology.org/2026.findings-acl.2051/) already decomposes concerns, retrieves manuscript evidence, and plans responses. [Paper2Rebuttal](https://aclanthology.org/2026.acl-long.2140/) also makes evidence-based planning inspectable and includes human checkpoints, so planning transparency and human oversight are not novel by themselves. [The Agentic Scientist](https://pub.sakana.ai/agentic-scientist/) likewise orchestrates external coding agents for evidence-grounded experiments. RebuttalFlow's distinguishing design is to connect these concerns in a rebuttal-specific chain: **review concern → locked experiment or imported result → checked claim → exact approved reply**. This is a difference in system design and evaluation target, not a measured performance ranking.

## A recorded model run: from review to reply

What happens when the reviewer is right to ask for a control? In this separate **GPT-6.1-Sol** rehearsal, the planner routed 23 fictional issues and locked three protocols. For the question about unordered pairs, the generated CPU experiment found that the preferred offset representation switched with noise level. The author's draft reports the counterexample instead of claiming that binning always helps.

[![One recorded case: follow the reviewer's question through a locked experiment and four results to the full answer to R1-Q01. Synthetic data, not paper results.](docs/assets/showcase-en.png)](docs/assets/showcase-en.png)

Read [the original four-question R1 letter](website/src/data/showcase-r1.txt) alongside [the locked protocol and seed summaries for Q01](website/src/data/research-showcase.json). The letter distinguishes a measured counterexample (Q01), object properties from spatial relations (Q02), noisy observations from wrong training labels (Q03), and evidence from a theorem (Q04). All three CPU experiments finished. The next letter, R2, exceeded the 9,500-character limit; neither letter went through Critic review or publication.

## Start here

A reviewer asks, *“Would the method still win if order didn't matter?”* Your first draft reports the result for ordered pairs. The number is right, but it doesn't answer the question. In the [offline example](examples/rebuttal_demo/reference/R1-final.md), the Critic sends the draft back: on unordered pairs the ranking reverses. The final reply keeps both results and narrows the claim. These are simulated measurements, not paper results.

| What would you like to do? | Start with | What you get |
| --- | --- | --- |
| Understand the workflow without installing anything | [Interactive Studio](https://zhoujun-ye.github.io/RebuttalFlow/#studio) | A browser rehearsal with two decisions for you to make. No account. |
| Produce a complete set of files on your computer | [Local quickstart](#quickstart) | Three reviewer letters, their earlier drafts, evidence and submission previews. No model calls. |
| Check a draft against results you already have | [Public case study](https://zhoujun-ye.github.io/RebuttalFlow/#evidence-audit) · [Try your own table](#audit-a-draft) | A claim-by-claim report. No new experiment required. |
| Work with private reviews or an external coding agent | [Beyond the demo](#beyond-the-demo) | Separate instructions for fictional agent rehearsals and real author-visible reviews. |

### Your first run: use the browser

1. Open the [Studio](https://zhoujun-ye.github.io/RebuttalFlow/#studio). Leave **Sandbox Demo** selected. Click **Load Demo**, then **Run Workflow**. Use the sample, not your paper URL or login.
2. At the first pause, read the three sample issues in the inspector. Check each one, then click **Confirm & Resume**. This is where you check that the reviewer actually asked the question the workflow is about to answer.
3. Select the evidence or drafting node to inspect the comparison and the change from draft v1 to v2. The event log below the canvas records the transitions.
4. At the second pause, choose **Sign Approval & Dry-Run**. You'll see the exact note that *would* be sent. A **dry-run** is a preview, not a post. For a second pass, use **Reset** and try changing one character at the approval gate: the old approval no longer matches.

<a name="quickstart"></a>

## Quickstart: generate your first reply locally

**You'll need:** Git and Python **3.11 or newer** on macOS or Linux. Use a terminal and keep it open through the steps below. Downloading the repository and installing dependencies needs internet access; the demo itself runs offline. No API key, GPU, TeX installation or OpenReview account is required. For a no-install option on any platform, use the Studio above.

**1. Get the project.** If you already have a checkout, open a terminal in the folder containing `pyproject.toml` and skip the clone.

```sh
git clone https://github.com/Zhoujun-Ye/RebuttalFlow.git
cd RebuttalFlow
python3 --version
```

**2. Install in a virtual environment.** This keeps the project's packages separate from your system Python. If the version above is older than 3.11, use an installed newer interpreter (for example `python3.12` instead of `python3` on the first line).

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
rebuttal --help
```

If you see the CLI's command list, installation worked. You don't need to configure an agent or run `rebuttal init` for this demo.

**3. Run the fictional review.** `DEMO` names a new, empty directory for this run. Keep using the same terminal so the variable remains set.

```sh
DEMO="$(mktemp -d)"
python examples/rebuttal_demo/run.py --output "$DEMO"
```

Look for **`Verified; no submission.`** followed by the results path. The script runs ten small CPU experiments for 23 fictional questions from three reviewers. The experiments execute locally; the data, Author, Critic and approvals are scripted for the exercise.

**4. Read one letter before exploring the logs.** These commands list what you produced and print the first reviewer's final reply:

```sh
ls "$DEMO/deliverables"
cat "$DEMO/deliverables/R1-final.md"
```

| Inside `$DEMO/deliverables/` | What to look for |
| --- | --- |
| `R1-v1.md` → `critiques.json` → `R1-final.md` | Find **R1-Q01** in both drafts. What did the first one leave out? The Critic's feedback explains the added comparison. |
| `verification.json` | Follow the issue to its run and evidence. For this demo, `published: 0` is the **expected** outcome. |
| `preview.json` and `R1-dry-run.json` | Compare the reviewed text with the proposed submission. These are local files, not OpenReview receipts. |

For the raw measurements, open `$DEMO/.rebuttal/runs/`. The hidden `.rebuttal/` folder is the working record; `deliverables/` is the convenient reading copy. To keep a run long term, choose a new directory of your own for `--output` instead of a temporary one. [Full demo walkthrough](examples/rebuttal_demo/README.md) · [Read the reference reply without running anything](examples/rebuttal_demo/reference/R1-final.md)

<a name="audit-a-draft"></a>

## Already have results? Audit a draft

You can use just the audit, without running the rest of the workflow. From the installed checkout, try the bundled [Noise2Same case files](examples/public_evidence_audit/README.md). They pair public reviews and published numbers with an *illustrative* draft, not the authors' historical reply.

```sh
CASE=examples/public_evidence_audit
rebuttal draft evidence-audit --reviews "$CASE/reviews.yaml" \
  --results "$CASE/results.yaml" --draft "$CASE/draft.yaml"
```

The command prints a report. **Exit code 4 is expected for this sample:** a check needs attention, not a reinstall. To try your own material, make a private copy of the three files outside the repository:

```sh
CASE="$(mktemp -d)"
cp examples/public_evidence_audit/*.yaml "$CASE/"
printf 'Open this folder in your editor: %s\n' "$CASE"
```

- **`reviews.yaml`:** give each question an ID and keep the reviewer's exact words.
- **`results.yaml`:** enter the source, metric, unit and comparable conditions from your table. Leave missing measurements absent; don't turn them into zeros.
- **`draft.yaml`:** quote each sentence to check, link its review ID and specify its comparison. After editing the copies, rerun the `rebuttal draft evidence-audit` command in the same terminal. Leave `CASE` pointing to your private folder.

The report checks the comparisons **you annotated**. It doesn't detect all unmarked claims, decide whether the baselines are fair, or authorize submission. [Input format and exit codes](docs/cli-guide.md#audit-a-draft-against-existing-results)

<a name="beyond-the-demo"></a>

## Beyond the demo

- **Try an external agent on fictional reviews.** The [agent rehearsal](docs/cli-guide.md#run-an-external-agent-rehearsal) uses a separately installed Codex or Claude Code CLI on macOS. Unlike the scripted demo, it consumes subscription quota or API credit and its results can vary.
- **Use your own OpenReview forum.** Follow the [author workflow](docs/cli-guide.md#respond-to-an-author-visible-openreview-forum) from a personal macOS terminal, or use the [local Studio bridge](website/bridge/README.md). Keep the workspace outside Git. Review the exact excerpts and your venue's rules **before** authorizing disclosure to an external agent. This path proposes experiments; it does not run them or edit the manuscript. It ends at local submission preflight. A missing rebuttal invitation is not a reason to use Public Comment.
- **Understand or extend the harness.** External agents propose; only the Python Controller updates state. Protocols, runs and drafts are files, and state can be rebuilt from the append-only `.rebuttal/state/events.jsonl`. Start with the [architecture](docs/development/architecture.md) and [state model](docs/development/data-models-and-state.md).

**Preview the author workflow without logging in or sharing data.** After installation you can run this placeholder example as written. Notice that the global `--dry-run` comes **before** `review`: it prints a plan without creating a workspace or calling a model. Look for `"network_accessed": false` and `"experiments": "design only"`. For an actual private forum, follow the author guide to configure access and review what will be shared.

```sh
rebuttal --dry-run --project-dir "$HOME/rebuttal-private/my-paper" review codex \
  'https://openreview.net/forum?id=YOUR_FORUM_ID' --actor human:YOUR_NAME
```

### If you get stuck

| Symptom | What to do |
| --- | --- |
| `rebuttal: command not found` in a new terminal | Go back to the checkout and run `. .venv/bin/activate`, then `rebuttal --help`. No reinstall is needed if that environment is intact. |
| Python can't find `examples/rebuttal_demo/run.py` | Run the script from the cloned **RebuttalFlow** folder, not from the output folder. |
| The demo refuses to overwrite a directory | It preserves old results on purpose. Run `DEMO="$(mktemp -d)"` again and use the new directory; don't delete the old one. |
| The browser is waiting rather than advancing | Open the pending approval in the inspector. At the first gate all three sample issues must be checked before **Confirm & Resume** is enabled. |

<a name="roadmap"></a>

## 📍 Project status

**Available:** review triage, experiment execution, evidence checks, resumable workflows, and approval and publication controls. **Planned:** MCP adapter. Offline acceptance uses fixtures and mock transports; a dry-run is not a live OpenReview receipt. [Implementation roadmap →](docs/development/implementation-roadmap.md)

**What remains to be shown:**

- **Does the harness improve replies?** Run matched, budget-controlled comparisons on public or consented reviews against direct prompting, an evidence-grounded drafting workflow, and an unstructured coding agent. Use blinded human assessment of claim support and concern coverage; also report unresolved concerns, completion rate, author effort and compute cost. Separate cases where evidence already exists from those that require new experiments.
- **Which controls make a difference?** Ablate protocol locking and claim checks separately. Challenge the workflow with missing conditions, failed runs, opposing results, and stale artifacts. Measure both missed errors and valid claims incorrectly blocked. Approval integrity can be evaluated separately with deterministic failure tests.
- **Does it work outside the demo?** Replay a real-paper experiment in a pinned environment and use an independent evaluator to check that the code actually implements the locked comparison; a protocol hash alone cannot establish that. Then rehearse the author workflow through approval and dry-run. The GPT-6.1-Sol showcase stops at the draft-length gate, motivating a bounded, logged revision step that preserves evidence and claim coverage. The public-table example audits annotated claims, not free-form replies or a full real-paper reproduction.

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
