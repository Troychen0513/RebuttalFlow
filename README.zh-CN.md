<div align="center">

<img src="website/public/mark.svg" width="56" height="56" alt="RebuttalFlow 图标" />

# RebuttalFlow

**面向 Coding Agent 的外部科研工作流编排框架**

*它不是新的 Coding Agent，也不是松散的 Prompt / Skill 集合。它是一个文件优先、可审计的确定性外部框架，用来组织和约束 Claude Code、Codex 等现有智能体，完成从审稿拆解、锁定实验、证据校验到哈希审批发布的全流程。*

<p>
  <a href="https://zhoujun-ye.github.io/RebuttalFlow/">
    <img src="https://img.shields.io/badge/Live_Studio-在线交互演练-2563EB?style=for-the-badge" alt="在线交互演练" />
  </a>
  <a href="#15-秒离线演练">
    <img src="https://img.shields.io/badge/Python-3.11%2B-0F172A?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11+" />
  </a>
  <a href="docs/01_architecture.md">
    <img src="https://img.shields.io/badge/内嵌_LLM_SDK-0-059669?style=for-the-badge" alt="零内嵌 LLM SDK" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/License-MIT-475569?style=for-the-badge" alt="MIT License" />
  </a>
  <a href="https://github.com/Zhoujun-Ye/RebuttalFlow/stargazers">
    <img src="https://img.shields.io/github/stars/Zhoujun-Ye/RebuttalFlow?style=for-the-badge&color=F59E0B&labelColor=0F172A" alt="GitHub Stars" />
  </a>
</p>

<p>
  <a href="README.md">English</a> · <strong>简体中文</strong>
  &nbsp;&nbsp;|&nbsp;&nbsp;
  <a href="https://zhoujun-ye.github.io/RebuttalFlow/"><strong>🚀 在线交互工作台 ↗</strong></a> ·
  <a href="#快速开始">⚡ 快速开始</a> ·
  <a href="docs/cli-guide.md">📖 CLI 指南</a> ·
  <a href="docs/01_architecture.md">🏗️ 系统架构</a>
</p>

<br />

<a href="https://zhoujun-ye.github.io/RebuttalFlow/">
  <img src="docs/assets/workflow-studio-zh.png" width="100%" alt="RebuttalFlow 工作台暂停在确认分流节点：左侧为八节点工作流画布，右侧为节点检查器，底部为 events.jsonl 实时事件流" />
</a>

<sub>
  <strong>点击上方图片即可在线体验（零配置、无需账号，右上角支持中英切换）：</strong>
  亲眼看 8 节点流水线在 <code>HITL gate 01</code> 暂停等待人工确认、看 Critic 打回“报喜不报忧”的初稿，并在 <code>HITL gate 02</code> 试着篡改已批准回复中的 1 个字，观察哈希校验如何当场拦截发布。
</sub>

</div>

---

## 为什么需要 RebuttalFlow？

**Claude Code** 和 **Codex** 很擅长写实验代码与起草文本，但学术 Rebuttal 的风险往往无法仅靠 Prompt 约束解决：静默篡改实验协议、只挑好看的随机种子、回复引用未经核实的结果、进程中断后状态混乱，甚至让智能体意外接触 OpenReview 写入凭证。

**RebuttalFlow 在现有 Coding Agent 外部套上一层确定性的 Python 控制面。**

| 核心能力 | 原生 Coding Agent | Prompt / Skill 集合 | **RebuttalFlow** |
| :--- | :--- | :--- | :--- |
| **状态持久化与崩溃恢复** | 易失的对话上下文 | 靠自觉维护 Markdown 笔记 | 只追加 `events.jsonl` + `filelock` + 原子快照重建 |
| **实验协议完整性** | 可能静默修改指标或超参数 | 依赖模型口头遵守 | 规范化 `protocol_hash` 协议锁 + Git Worktree + 敏感路径 diff 守卫 |
| **失败与负面结果** | 容易被覆盖或选择性忽略 | 需人工反复检查 | 每次 Run 独立不可变归档，严禁静默丢弃反例与失败运行 |
| **回复质量核查** | 单次模型自评 | 软性主观打分 | 独立 Critic 退修环 + 确定性 Linter（字数、覆盖率、引用、匿名性、PDF 哈希） |
| **OpenReview 发布安全** | 存在凭证泄露或误发风险 | 无物理权限隔离 | 独立隔离 `publisher/`，仅 `cli/` 在一次性 `content_hash` 人工审批后可达 |
| **生态解耦** | 绑定单一运行时 | 绑定特定工具 | **0 内嵌 LLM SDK** — 统一调度 Claude Code、Codex、Mock 与 Manual |

---

## 看它如何拦住“报喜不报忧”的初稿

在内置的[离线演练](examples/rebuttal_demo/README.md)中，审稿人 **R1** 提问：

> *如果顺序并不重要，把偏移量分桶，还会比使用连续偏移量更好吗？*

锁定协议后的配对实验在 3 个随机种子 × 256 组配对抽样上运行（`E001`），完整观测如下*（离线仿真观测，非真实论文指标）*：

| 配对条件 | 分桶偏移准确率 | 连续偏移准确率 | 结论 |
| :--- | :---: | :---: | :--- |
| **有序（Ordered）** | **82.3%** | 74.9% | 分桶领先 |
| **无序（Unordered）** | 73.7% | **78.0%** | **排序反转** |

Author **初稿（v1）** 只写了有利的有序切片。独立 **Critic** 审查后给出 `verdict: "revise"`，要求补全无序对照；Author 在 **v2**（[`R1-final.md`](examples/rebuttal_demo/reference/R1-final.md)）中如实报告反转并收窄主张，并由 [`critiques.json`](examples/rebuttal_demo/reference/critiques.json) 逐项留痕：

```diff
  With matched draws on ordered pairs, bucket accuracy was 82.3% versus
- 74.9% for a continuous offset. [E001, C001]
+ 74.9% for a continuous offset. On unordered pairs the bucket and
+ continuous scores were 73.7% and 78.0%, respectively. The ordered-pair
+ advantage did not carry over. [E001, C001]
```

> 回归测试甚至会故意对调 v2 中的 `73.7%` 与 `78.0%`，验证 Critic 会再次退修，绝不按版本号放行。

---

## 架构一览

RebuttalFlow 通过静态 AST 测试强制约束 **Layer 0–5 单向无环依赖**。外部 Coding Agent 在剥离敏感环境变量的子进程与隔离 Worktree 中运行；只有 Python `Controller` 能写入状态，只有人类触发的 CLI 才能调用 `publisher/`。

```mermaid
flowchart TB
  CLI["L5 · CLI (rebuttal)"]
  ORCH["L4 · 工作流编排器 (orchestrator/)\n阶段调度 · HITL 暂停 · 断点恢复 · 有界修复"]
  OUT["L3 · 外环 (outer_loop/)\n审稿同步 · 分流 · 起草 · 确定性 Linter · LaTeX"]
  IN["L3 · 内环 (inner_loop/)\n协议锁 · Worktree · GPU 调度 · 证据校验"]
  ADP["L3 · 外部 Agent 适配层 (adapters/)\nClaude Code · Codex · Mock · Manual\n（环境变量脱敏 · 0 LLM SDK）"]
  CTRL["L2 · Python Controller\n唯一状态写入者 · 预算与乐观锁校验"]
  STATE["L1 · File-First 状态内核\nevents.jsonl · filelock · 原子快照"]
  MOD["L0 · 纯 Pydantic v2 模型（无 I/O）"]
  PUB["L3 · 独立隔离发布器 (publisher/)\n一次性 content_hash + pdf_hash 审批门\n（仅 CLI 可达 · 与外部 Agent 彻底隔离）"]

  CLI --> ORCH
  CLI -.->|仅人工审批后| PUB
  ORCH --> OUT
  ORCH --> IN
  ORCH --> ADP
  OUT --> CTRL
  IN --> CTRL
  PUB --> CTRL
  CTRL --> STATE
  STATE --> MOD
  ADP -.->|仅依赖 models · 不碰状态| MOD

  style PUB fill:#FFF1F2,stroke:#E11D48,stroke-dasharray:5 4,color:#9F1239
  style CTRL fill:#EFF6FF,stroke:#2563EB,color:#1E3A8A
  style ORCH fill:#EFF6FF,stroke:#2563EB,color:#1E3A8A
```

### 严格解耦的三层判断

| 判断层级 | 检查目标 | 为什么必须彼此独立 |
| :--- | :--- | :--- |
| **1. 执行有效性（Execution Validity）** | 进程是否按预算与路径守卫正常跑完？ | 进程可以返回退出码 `0`，却漏掉一个随机种子或未写出 `metrics.json`。 |
| **2. 证据有效性（Evidence Validity）** | 所有运行是否匹配锁定 `protocol_hash`、公平对照且未隐匿失败？ | 完整且合规的配对实验依然可能推翻最初预期的排序。 |
| **3. 主张支持度（Claim Support）** | 已验证证据是否足以支撑论文中的具体主张？ | 有序条件下的胜出不能外推为无序条件下的优势，需显式映射与人工确认。 |

---

## 快速开始

### 15 秒离线演练

在 macOS 或 Linux 上准备好 **Python 3.11+** 与 **Git** 即可运行，**完全离线——无需 API Key、大模型、GPU、TeX 或 OpenReview 账号**：

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .

DEMO="$(mktemp -d)"
python examples/rebuttal_demo/run.py --output "$DEMO"
```

演练会自动处理 23 条虚构审稿问题、锁定 10 个实验协议、在独立 Git Worktree 中运行 183 行 CPU 观测、完成两轮 Author/Critic 退修，并校验 3 份 `submit --dry-run` 载荷。运行后可直接对比 R1 的初稿与定稿：

```sh
diff -u "$DEMO/deliverables/R1-v1.md" "$DEMO/deliverables/R1-final.md"
```

### 按需选择你的使用方式

| 你想做什么 | 命令 / 入口 | 运行方式与安全边界 |
| :--- | :--- | :--- |
| **浏览器零配置体验** | [**打开在线交互工作台 ↗**](https://zhoujun-ye.github.io/RebuttalFlow/) | 无需安装。交互体验 8 节点工作流、HITL 暂停审批、Critic Diff 与故障注入。 |
| **细读离线演练产物** | [`examples/rebuttal_demo/README.md`](examples/rebuttal_demo/README.md) | 逐文件核对锁定协议、Run 清单、证据表、审校记录与 dry-run 载荷。 |
| **用已有结果核对回复草稿** | `rebuttal draft evidence-audit`（[公开案例](examples/public_evidence_audit/README.md)） | 导入审稿摘录、结果和带主张标注的草稿，输出支持、反例与证据缺口；不调用模型。 |
| **用外部 Agent 跑演练** | `rebuttal demo codex` 或 `rebuttal demo claude`（[文档](docs/cli-guide.md#run-an-external-agent-rehearsal)） | 在 macOS 沙箱中调用 Codex 或 Claude Code 处理 23 条虚构问题，止步于 dry-run。 |
| **处理自己的 OpenReview 论文** | `rebuttal review codex URL` 或 `rebuttal review claude URL`（[文档](docs/cli-guide.md#respond-to-an-author-visible-openreview-forum)） | 终端只读登录 OpenReview；分享前先人工核对摘录与会议政策，并确认接收数据的 Agent。 |
| **在本机启动可视化工作台** | `python website/bridge/server.py`（[文档](website/bridge/README.md)） | 仅监听本机 `127.0.0.1:8765`；密码仅存本机内存、绝不落盘或传给 Agent，无 live 发布接口。 |

---

## 故障注入测试与 File-First 工作区

<details>
<summary><strong>展开查看 10 项离线故障注入保障与 <code>.rebuttal/</code> 目录结构</strong></summary>

<br />

测试套件在离线环境下覆盖了 10 类高风险故障注入场景（见 [`docs/06_verification_and_testing.md`](docs/06_verification_and_testing.md)）：

- **FI-01 / FI-02（崩溃恢复）：** 工作流或快照写入中途进程崩溃不损坏 `events.jsonl`，`rebuttal state rebuild` 可重建逐字节一致的快照。
- **FI-03（并发冲突）：** `--expected-version` 乐观锁 + `filelock` 杜绝双 Agent 并发静默覆盖。
- **FI-04 / FI-06（资源安全）：** 自动回收死进程遗留的 GPU 僵尸锁；超时通过进程组（`os.killpg`）彻底清理子进程；OOM 绝不私自修改 `batch_size`。
- **FI-05（证据溯源）：** 缺失 `metrics.json`、`NaN` 指标或漏种子均被拒绝验证并禁止引用。
- **FI-07 / FI-10（Agent 越权拦截）：** 篡改锁定协议或修改 `sensitive_paths` 触发 `rejected_by_guard` → `needs_human_review`；外部 Agent 子进程启动前剥离 `OPENREVIEW_*` 等宿主凭证。
- **FI-08 / FI-09（发布安全）：** 审批后改动草稿或 PDF 的任意 1 个字符立即使审批单失效（`content_hash` 不匹配）；网络超时绝不乐观标记为 `submitted`。

```text
.rebuttal/
├── config.yaml        # 项目配置、会议规则、敏感路径、Agent 适配器与预算
├── raw_reviews/       # 不可变 OpenReview 原始 JSON 快照与索引
├── state/             # Controller 独占：只追加 events.jsonl + 原子快照
├── tasks/ & runs/     # 锁定后的 task_spec.yaml + 不可变 Run 日志、补丁与指标
├── evidence/ & claims/# 通过校验的统计表格 + 人工确认的 Claim-Evidence 映射
├── drafts/ & audits/  # 版本化回复草稿、Critic 审校报告、确定性 Linter 报告
├── dispatches/        # 每次外部 Coding Agent 派发的完整审计记录
└── approvals/         # 绑定哈希的一次性审批单与提交回执
```

</details>

---

## 演进路线图

RebuttalFlow 按三阶段务实推进——先可靠自动化已知流程（A），再主动发现论证缺口（B），最终沉淀为通用科研基础设施（C）：

| 阶段 | 范围与交付 | 当前状态 |
| :---: | :--- | :---: |
| **A** | **Phase 0–4 · 论文 Rebuttal 全流程编排** — 状态内核、OpenReview 同步、Triage、外部 Agent 适配层、协议锁、Worktree/GPU 调度、Evidence 校验、LaTeX/PDF 审计、Author/Critic 闭环、隔离 Publisher 与交互式工作台。 | **已实现，离线验收** |
| **B** | **Phase 5 · 主动科研诊断（Claim-Driven）** — 从正文提取核心 Claim、自动分析证据覆盖缺口、提出可证伪假设与反例测试。 | **下一阶段** |
| **C** | **Phase 6 · 通用 Research Harness** — 将工作流抽象为插件，扩展支持论文复现、消融研究、Baseline 对比、鲁棒性评估与错误分析。 | **规划中** |

离线验收覆盖公开案例、守卫和模拟传输。面向作者的 OpenReview 快捷流程只设计实验，止步于本地提交预检；预检不等于真实发帖成功。MCP 尚未实现。

---

## 文档导航与引用

| 文档 | 说明 |
| :--- | :--- |
| [`docs/cli-guide.md`](docs/cli-guide.md) | 完整 CLI 使用指南（`review` / `issue` / `task` / `evidence` / `paper` / `draft` / `workflow` / `approval` / `submit`） |
| [`docs/README.md`](docs/README.md) | 架构、数据模型、状态机、安全边界与测试规范总索引（`01`–`08`） |
| [`AGENTS.md`](AGENTS.md) | 面向人类开发者与 Coding Agent 的全局不变量与开发工作流 |
| [`website/README.md`](website/README.md) | 交互式工作台的本地构建、验证与 GitHub Pages 部署说明 |

### 引用（BibTeX）

如果 RebuttalFlow 帮助了你的科研工作流或 Harness 工程实践，欢迎点亮 Star 或按如下方式引用：

```bibtex
@software{rebuttalflow2026,
  title  = {RebuttalFlow: An External Research Workflow Orchestration Framework},
  author = {Zhoujun Ye},
  year   = {2026},
  url    = {https://github.com/Zhoujun-Ye/RebuttalFlow}
}
```

<div align="center">
  <sub>如果 RebuttalFlow 对你的下一次 NeurIPS / ICLR / ICML Rebuttal 有帮助，欢迎在 GitHub 上点一颗 ⭐！</sub>
</div>
