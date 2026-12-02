export const site = {
  name: "RebuttalFlow",
  repository: "https://github.com/Zhoujun-Ye/RebuttalFlow",
  offline: 'work=$(mktemp -d)\npython examples/lightweight_workspace_demo/run.py --output "$work"\nrebuttal --project-dir "$work" ui',
  codex: "rebuttal setup codex --write",
};
export const source = (path: string) => site.repository + "/blob/HEAD/" + path;
export const auditCommand = 'python examples/public_evidence_audit/review_pack.py "$(mktemp -d)"';

export const bibtex = `@software{rebuttalflow2026,
  title  = {RebuttalFlow: An External Research Workflow Orchestration Framework},
  author = {Zhoujun Ye},
  year   = {2026},
  url    = {https://github.com/Zhoujun-Ye/RebuttalFlow}
}`;
