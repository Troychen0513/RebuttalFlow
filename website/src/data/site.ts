export const site = {
  name: "RebuttalFlow",
  repository: "https://github.com/Zhoujun-Ye/RebuttalFlow",
  version: "0.1.0",
  offline: "python examples/rebuttal_demo/run.py",
  codex: "rebuttal demo codex",
  forum: `rebuttal --project-dir "$HOME/rebuttal-private/my-paper" review codex \\\n  'https://openreview.net/forum?id=YOUR_FORUM_ID#discussion' --actor human:YOUR_NAME`,
  response: "rebuttal workflow run --response-only",
};
export const source = (path: string) => site.repository + "/blob/HEAD/" + path;
