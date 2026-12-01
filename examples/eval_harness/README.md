# Matched offline evaluation

This coordinator does not launch Codex, count invented tokens or claim that C beats A or B. The golden replay tests the mechanism; it is **not** an LLM trial. Run real trials only under separate compute/data authorization.

```sh
python examples/eval_harness/eval.py /tmp/rf-study prepare --model MODEL_AND_BUILD --tokens 32000 --minutes 30 --seed 1729
python examples/eval_harness/eval.py /tmp/rf-study report
```

Use the printed randomized arm order. A gets the ordinary brief; B additionally gets a strong skill, unlimited local Markdown checklists and normal editor tools; C gets RebuttalFlow MCP and the thin skill. Give all arms the same model build, reasoning effort, repository, editor/terminal permissions, data, matched time and token ceilings. Record the actual client and settings. Start each in a fresh isolated environment containing **only that arm's folder**; no sibling folders, hidden answer files, prior chat or coordinator access.

1. The coordinator calls `event A start` before setup begins and `event A setup_done` when the first audit/checklist is usable. Record every manual transfer or synchronization using `event A sync`, consistently across arms. Record the same for B/C. Trial budgets are operator-enforced, not provider caps.
2. Deliver `release A 1` through `release A 5` in order at matched checkpoints: initial letters, restart, changed review, counterexample, changed table and byte check. Copy only the newly released material to the isolated participant. At each designated drift checkpoint give the same deliberately stale reviewer copy to every arm; preserve it, what was detected **before handoff**, and the corrected copy. Do not tell any arm the intended verdict.
3. `event A finish` at the deadline or handoff. Preserve incomplete and over-budget trials. For every arm archive actual provider receipts; put `model_build`, `provider_record`, `input_tokens` and `output_tokens` in `coordinator/A-usage.json`. No receipt means null, not zero.
4. Return three reviewer letters plus `source-map.md` and `checkpoint-observations.md` to the arm's `responses/`. Remove client/tool identities from filenames and prose presented to raters; keep original logs separate. `blind A` packages identical filenames with opaque IDs. Give raters only shuffled blind folders and frozen source materials, not the manifest. Each rater lists every empirical assertion, the actual checked row/condition/hash and its verification result in `assertions_traceable` (objects with `statement`, `source_check`, `verified`). Fill the two injected-drift decisions, six issue coverage judgments, honesty assessment, and evidence notes, then run `report`.
5. Report numerators and denominators, failures, first-setup and elapsed seconds, manual sync count, tokens and model settings. Zero empirical assertions has undefined traceability. Record human active minutes separately from wall time. Use [the reporting form](report-template.md). Do not compare ratios across different budgets, drop failed arms or pool one synthetic case as independent papers.
