export const site = {
  name: "RebuttalFlow",
  repository: "https://github.com/Zhoujun-Ye/RebuttalFlow",
  offline: "python examples/rebuttal_demo/run.py",
  codex: "rebuttal demo codex",
  forum: `rebuttal --project-dir "$HOME/rebuttal-private/my-paper" review codex \\\n  'https://openreview.net/forum?id=YOUR_FORUM_ID#discussion' --actor human:YOUR_NAME`,
};
export const source = (path: string) => site.repository + "/blob/HEAD/" + path;
export const auditCommand = [
  "CASE=examples/public_evidence_audit",
  'rebuttal draft evidence-audit --reviews "$CASE/reviews.yaml" \\',
  '  --results "$CASE/results.yaml" --draft "$CASE/draft.yaml"',
].join("\n");

export const bibtex = `@software{rebuttalflow2026,
  title  = {RebuttalFlow: An External Research Workflow Orchestration Framework},
  author = {Zhoujun Ye},
  year   = {2026},
  url    = {https://github.com/Zhoujun-Ye/RebuttalFlow}
}`;
