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

## When one result changes three replies

R1 gets the corrected number, but R3 still gets the old one. A shuffled control reverses an apparent gain, but the manuscript still claims it generalizes. After several chats, nobody remembers which reviewer asked for the missing experiment.

Keep using your editor and agent. RebuttalFlow keeps the original quotes, evidence, edits and replies in a local `.rebuttal/` directory. When a linked result changes, it shows which replies need attention and can block their export. It checks recorded relationships, not the truth of arbitrary prose.

<a name="quickstart"></a>

## Five-minute quickstart: choose a tier

Install once with Git and Python 3.11+ (macOS or Linux). Skip the clone if you have the checkout. Installation may need internet; the examples below run offline. No API key or account is needed.

```sh
git clone https://github.com/Zhoujun-Ye/RebuttalFlow.git
cd RebuttalFlow
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

### Tier 1: check an existing draft

From the checkout, run a real audit before creating a workspace. The [public Noise2Same case](examples/public_evidence_audit/) pairs published numbers with an illustrative draft.

<a name="audit-a-draft"></a>

```sh
CASE=examples/public_evidence_audit
rebuttal draft evidence-audit --reviews "$CASE/reviews.yaml" \
  --results "$CASE/results.yaml" --draft "$CASE/draft.yaml"
```

**Expected: exit 4**, with a report identifying comparisons that do not hold. Inspect the cited conditions; change the three inputs to check your own annotated claims. Nothing was submitted or saved.

### Tier 2: work in your paper directory

Start in a private paper directory containing `reviews.md`. Use headings like `# R1` and `# R2` for separate reviewers. The first command archives a snapshot; it does not pretend to have answered any questions.

```sh
rebuttal review import-text reviews.md
rebuttal setup codex
rebuttal setup codex --write
rebuttal next
```

Substitute `claude` or `cursor` for `codex` as needed. Setup previews the project-local config, and writes only with `--write`; existing conflicting settings are left alone. Open the configured project in your client and ask it to quote each concern, group overlaps and propose a plan. Review the actual quotes and versions before confirming. With **your own issue IDs and files**, a typical session is:

```sh
rebuttal plan confirm --all-proposed --actor human:author --reason "Checked quoted issues and scope"
rebuttal evidence import --file shuffled.csv --issue R1-Q1 --issue R3-Q1 --actor human:author
rebuttal manuscript sync M1 --base HEAD --issue R2-Q1 --summary "Defined k in Methods" --actor human:author
rebuttal audit
rebuttal export
```

Link an explicit claim assessment when the result contradicts a claim ([format](docs/cli-guide.md#use-existing-results-and-manuscript-edits)). A spreadsheet's minus sign is not itself a verdict. If only R1 is fixed, audit and strict export can still return **4** for R3. Correct the outstanding bindings and rerun both. A clean export writes one Markdown file per reviewer; export is not publication.

### Tier 3: inspect the whole chain, or run a controlled experiment

Try the [synthetic three-reviewer week](examples/lightweight_workspace_demo/) from the checkout. It actually registers a Git diff, imports an adverse CSV, changes one approved digit, blocks drift, repairs the letters and exports them. The last command prints a loopback URL for the three-view inspector; stop it with Ctrl-C.

```sh
DEMO="$(mktemp -d)"
python examples/lightweight_workspace_demo/run.py --via mcp --output "$DEMO"
cat "$DEMO/rebuttal-export/R3.md"
rebuttal ui --project-dir "$DEMO" --port 0
```

Use `--via cli` and a fresh directory for the same rehearsal without MCP. For a missing local experiment, use [protocol approval and worktree execution](docs/cli-guide.md#run-a-local-experiment); `workflow run --response-only` and `workflow resume` stop at human decisions. Neither the inspector nor MCP signs or sends a reply. The old [ten-run CPU rehearsal](examples/rebuttal_demo/) and [no-install public Studio](https://zhoujun-ye.github.io/RebuttalFlow/#studio) remain separate examples.

**What was measured:** [offline replay report](examples/eval_harness/offline-report.md). The [matched A/B/C kit](examples/eval_harness/) records time, tokens, human syncs and blinded quality judgments. Neither a real-model comparison nor a timed first-time user study is reported. Five minutes is the onboarding target, not a measured guarantee.

<a name="beyond-the-demo"></a>

**Private reviews:** only share excerpts with an external agent when your venue permits it. Follow the [author-visible forum guide](docs/cli-guide.md#respond-to-an-author-visible-openreview-forum). A missing official rebuttal invitation is not permission to use Public Comment.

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

<a name="roadmap"></a>

## 📍 Project status

**Available locally:** CLI, twelve stdio MCP tools, optional thin skill, three-view inspector and reviewer export, alongside the controlled experiment workflow. Offline acceptance uses fixtures and mock transports; a dry-run is not a live OpenReview receipt. [Implementation roadmap →](docs/development/implementation-roadmap.md)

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
