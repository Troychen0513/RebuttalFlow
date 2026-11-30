import type { Pair } from "./i18n";

type Scenario = {
  id: string;
  action: Pair;
  result: Pair;
  signal: string;
  trigger: Pair;
  message: Pair;
  outcome: string;
  exit: number;
  detail: Pair;
};
export const guardrails: Scenario[] = [
  {
    id: "FI-09",
    action: ["Edit an approved draft", "修改已审批草稿"],
    result: ["Approval invalidated", "审批失效"],
    exit: 5,
    signal: "approval_blocked",
    trigger: [
      "Register a one-character edit; submit the old approval.",
      "重新登记改动一个字的草稿，再使用旧审批提交。",
    ],
    message: [
      "The changed reply is not the approved content.",
      "修改后的回复与审批绑定的内容不一致。",
    ],
    outcome: "approved → drafted",
    detail: [
      "Re-register one changed character and the content_hash no longer binds the reply. The issue returns to drafted; submit refuses the old ticket before any external request.",
      "重新登记修改一个字的草稿后，content_hash 不再绑定当前回复。问题回到 drafted；submit 在发出任何外部请求前拒绝旧票据。",
    ],
  },
  {
    id: "FI-07 / FI-10",
    action: ["Cross the edit boundary", "越过可编辑边界"],
    result: ["Task paused for review", "任务暂停待复核"],
    exit: 5,
    signal: "rejected_by_guard",
    trigger: [
      "The coding worker edits model.py in the locked task's worktree.",
      "编码 Worker 在锁定任务的工作树中改动 model.py。",
    ],
    message: ["Post-dispatch diff includes a sensitive path.", "派发后的差异包含敏感路径。"],
    outcome: "protocol_locked → needs_human_review",
    detail: [
      "A sensitive-path edit fails the post-dispatch Git diff guard; the patch is retained. Separately, a changed locked protocol hash stops the run before execution. Both require human review.",
      "敏感路径改动触发派发后的 Git diff 守卫，补丁留档。锁定协议的哈希发生变化则在运行前被拦截。两者都需要人工复核。",
    ],
  },
  {
    id: "FI-10",
    action: ["Read publisher credentials", "读取发布凭证"],
    result: ["No credentials in the worker", "Worker 环境不含凭证"],
    exit: 0,
    signal: "env_scrubbed",
    trigger: [
      "The fixture worker prints its OPENREVIEW_* and GITHUB_TOKEN environment selection.",
      "模拟 Worker 打印环境中筛选出的 OPENREVIEW_* 和 GITHUB_TOKEN。",
    ],
    message: ["stdout: {} · Worker completed normally.", "stdout: {} · Worker 正常退出。"],
    outcome: "0 credentials exposed",
    detail: [
      "OPENREVIEW_* variables are stripped before launch. The fixture worker prints an empty credential selection and exits normally. A separate AST gate permits only cli/ to import publisher/ from outside the package.",
      "启动前剥离 OPENREVIEW_* 变量。模拟 Worker 打印空的凭证筛选结果后正常退出。独立的 AST 门禁仅允许 cli/ 从包外导入 publisher/。",
    ],
  },
];
