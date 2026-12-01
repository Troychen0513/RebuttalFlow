# 改进专题 2：Agent 原生零摩擦接口与轻量化闭环引擎（Phase W2 / W3）

> **对应规划章节：** [v0.2 轻量化规划 §4, §5 & §8 (Phase W2, W3)](../design/integrated-rebuttal-workspace-v0.2.md)  
> **关联现有规范：** [系统架构](../development/architecture.md) · [安全与接口](../development/security-and-interfaces.md) · [审稿与回复外环](../development/review-and-response.md) · [实验与证据内环](../development/experiments-and-evidence.md)

---

## 1. 为什么把「MCP + Thin Skill 零摩擦接入」前置为 P0（Phase W2）？

研究者做 Rebuttal 时，每天打开的是 **Codex / Claude Code / Cursor + 终端**，而不是一套全新的独立网页平台。  
要让产品真正产生社区影响力，必须做到：**上手成本和装一个 Skill 一样低，但背后的跨 Reviewer 一致性、防漂移和实验证据管理比 Skill 强一个量级。**

因此本专题按实施先后分为两部分：
1. **Phase W2（P0 前置）：Agent 原生零摩擦接口平面** —— 仅 ~12 个紧凑的 MCP/CLI 工具 + 极薄 Thin Skill + `compute_next_actions()` + 5 分钟上手入口（支持 Tier 1 独立审计与 Tier 2 原生嵌入）。
2. **Phase W3（P0 核心）：轻量化策略闭环与动态研究反馈** —— 6 类策略分支、跨 Reviewer 共享任务、3 道自然决策门、反例回流（Gate 2）与跨 Reviewer 漂移审计。

---

## 2. Phase W2：Agent 原生零摩擦接口平面（MCP + Thin Skill + CLI）

所有外部交互面位于 **Layer 5**，统一复用 `controller/`，绝不各自维护状态：

| 接口面 | 路径与定位 | 职责与安全边界 |
| --- | --- | --- |
| **MCP Server（新增，P0）** | `src/rebuttalflow/mcp/`（启动入口 `rebuttal mcp serve`） | 采用**零新增重型依赖的标准 stdio JSON-RPC 2.0 协议**实现 MCP 工具服务，直连 Codex / Claude Code / Cursor。仅暴露只读查询、结构化提案、BYOE/BYOM 登记与确定性审计；**严禁导入 `publisher/` 或 `state/`，严禁绕过人类决策门**（遵守 `tests/unit/test_architecture_layers.py` 中 `ALLOWED["mcp"]` 规则） |
| **Thin Agent Skill（新增，P0）** | `skills/rebuttalflow/SKILL.md`（同步打包进 wheel 便于 `rebuttal setup` 分发） | 极薄引导手册（<100 行）：教 Agent 发现 `.rebuttal/`、读 `project_status`、批量提议、随手登记 BYOE/BYOM、在 3 道门停下问人。**零状态存储、零业务逻辑复制** |
| **CLI（`--json` 契约，P0）** | `src/rebuttalflow/cli/` | 一键配置（`rebuttal setup codex\|claude\|cursor [--write]`）、便捷导入与同步（`rebuttal review import-text`、`rebuttal evidence import`、`rebuttal manuscript sync`）、查询与审计（`rebuttal status`、`rebuttal next`、`rebuttal impact`、`rebuttal stale`、`rebuttal audit`）、批量确认（`rebuttal plan confirm`、`rebuttal adapt confirm`）、粘贴就绪导出（`rebuttal export`）及唯一合法的 `submit` 发布入口 |
| **External Agent Adapters（P1）** | `src/rebuttalflow/adapters/` | 当用户开启 Tier 3 后台受控实验/起草时，以沙盒方式主动调度 Codex / Claude Code / Mock / Manual |

### 2.0 60 秒零配置接入与临门一脚导出（高杠杆采用设计）

为了消除真实研究者在 7 天 Deadline 下的最后一公里阻力，W2 必须内置三项极轻量、极高频的便利命令：
1. **`rebuttal setup <codex|claude|cursor> [--write]`**：默认打印可直接复制的 MCP Server 配置片段（指向当前环境 `rebuttal mcp serve --project-dir ...`）与 Thin Skill 安装路径；传入 `--write` 时安全写入目标客户端配置或项目本地 `.codex/` / `.claude/` 目录，避免用户手写 JSON/TOML。
2. **本地评审文本一键导入（`rebuttal review import-text <file.md|txt>`）**：无需配置 OpenReview 账号或 API，直接把网页上复制的评审 Markdown/纯文本作为不可变 `ReviewSnapshot` 入库，让 Tier 1 / Tier 2 真正 5 分钟内跑通。
3. **粘贴就绪导出（`rebuttal export [--output <dir>]`）**：即使作者不启用自动 Publisher，也能一键导出按 Reviewer 拆分的干净 Markdown 回复文件（如 `R1.md`、`R2.md`、`General.md`），自动去除内部追踪注释并附带精确字符/词数检查摘要，同时若存在未清零的 `stale` / `cross_reviewer_drift` 则醒目警示（默认严格模式拒绝静默导出过时草稿，可用 `--allow-stale` 仅做草稿预览导出）。

### 2.1 紧凑的 12 个核心工具契约（MCP 与 CLI `--json` 1:1 映射）

刻意把工具数精简收敛到 **12 个高内聚工具**，降低 Agent 的工具选择负担与 Token 消耗（所有工具底层统一调用 `controller/`、`orchestrator/`、`outer_loop/` 或 `inner_loop/`，严格与 W1 已落地的 `Domain` / CLI 语义对齐）：

#### A. 态势感知与只读查询（5 个，零副作用）
1. `project_status` — 返回项目元信息、4 概念进度汇总（Issues / Plan / Evidence & Edits / Replies）、陈旧项计数（`evaluate_staleness`），以及排好优先级的 `next_actions` 队列（合并 status 与 next_actions，减少往返调用；等价 CLI：`rebuttal --json status` / `rebuttal --json next`）。
2. `list_issues` — 按 Reviewer / Cluster / Status / Disposition / Stale 过滤列出 Issue 概览（等价 CLI：`rebuttal --json issue list`）。
3. `get_context` — 按 `entity_type` (`issue | cluster | strategy | task | evidence | manuscript_change | response`) 与 `entity_id` 拉取完整上下文包（含不可变原话、关联证据/改动与其他 Reviewer 对同一 Cluster 的立场）。
4. `get_manuscript_status` — 当前 Git diff 摘要、已登记 `ManuscriptChange` 与可选 `PaperBuild` 标签索引（等价 CLI：`rebuttal --json manuscript list`）。
5. `evaluate_impact` — 运行确定性 `analyze_impact()`，输入刚更新的 `evidence` / `manuscript_change` / `strategy` / `claim` / `review_snapshot`，即时返回受影响的 Reviewer 列表、待修订草稿与潜在跨评审矛盾（等价 CLI：`rebuttal --json impact <type> <id>`）。

#### B. 结构化提案与外部导入（6 个，全部经 Controller 强校验）
6. `propose_plan` — 一次性批量提交原子 Issue 拆解、跨 Reviewer `IssueCluster` 与 6 类 `ResponseStrategy`（以及可选 `TaskSpec` 草案），供人类在 **Gate 1** 一次确认，避免来回多次打断。
7. `record_external_result` — **BYOE 核心入口**：调用 `Domain.record_external_result()` 登记外部 Slurm/Colab/CSV/JSON/Markdown 实验结果或已有论文表格为 `Evidence (provenance_kind="external_import" | "manuscript_existing")`，并返回即时的 `evaluate_impact` 预览（等价 CLI：`rebuttal evidence import`）。
8. `record_manuscript_change` — **BYOM 核心入口**：调用 `sync_manuscript()` 从当前 Git diff 或手动摘要登记 `ManuscriptChange` 并关联 `issue_ids` / `strategy_ids`，自动标脏受影响的旧草稿（等价 CLI：`rebuttal manuscript sync`）。
9. `create_or_update_task` — 从已确认策略创建/修订本地受控实验或分析任务（支持多 `linked_issue_ids` 共享任务；等价 CLI：`rebuttal task create`）。
10. `propose_adaptation` — 当新证据削弱/推翻原主张或无定论时，调用 `Domain.propose_adaptation()` 提交 `StrategyReevaluation` 提案（含 `claim_impacts`、`verdict` 与可选新版策略草案），供人类在 **Gate 2** 拍板（等价 CLI：`rebuttal adapt propose`）。
11. `propose_response_update` — 提交某位 Reviewer 的 `ResponseBlock` 更新提案（带 `expected_version` 与关联 `issue_ids` / `strategy_ids` / `evidence_ids` / `manuscript_change_ids`）。

#### C. 确定性审计（1 个，零副作用）
12. `run_audit` — 一键运行确定性全量检查：问题覆盖率与显式处置、数字与证据溯源（标明 `local_controlled` vs `external_import`）、论文引用、陈旧状态（`stale`）、跨 Reviewer 立场漂移（`cross_reviewer_drift`）与会议字数/匿名性限制（等价 CLI：`rebuttal --json audit`）。

#### D. 人类独占决策门（3 道自然门，经 CLI 或本地检查台由具名人类执行）
收口为 **3 个清晰命令（保留 W1 `--file` 精确版本锁契约，并增量支持免手写 JSON 的快捷选项）**：
- **Gate 1（批量计划确认）**：`rebuttal plan confirm --file plan.json --actor human:<name> --reason "<reason>"`（W1 已实现）；W2 增量支持 `--all-proposed`（预览或一键批量确认当前所有 `proposed` 状态的 Issue / Cluster / Strategy，仍校验每项当前版本号与引用完整性）。
- **Gate 2（异常/反例与策略转向确认）**：`rebuttal adapt confirm <reevaluation_id> --expected-version <v> --actor human:<name> --reason "<reason>"`（W1 已实现；仅当新证据为 `weakens / refutes / inconclusive` 或触发策略转向时才强制阻断）。
- **Gate 3（终稿签发与独立发布）**：`rebuttal approval create ...` & `rebuttal submit ...`（严格保持内容 Hash 绑定与独立 Publisher 边界，MCP 永远不可调用）。

### 2.2 Thin Skill 交互协议（开箱即用的 5 分钟体验）

研究者在论文仓库打开 Codex / Claude Code 后，Thin Skill 仅规定 4 条极简铁律：
1. **先看事实源**：任何对话开始先调 `project_status`，绝不靠聊天记忆猜测哪些问题已答或哪些草稿已过期；
2. **批量提议、少打扰人**：解析审稿或调整计划时，用 `propose_plan` 打包呈现清晰摘要表，等用户在 Gate 1 一次确认；
3. **外部结果随手入库**：用户贴来集群实验表格或改完 `.tex` 时，主动调用 `record_external_result` / `record_manuscript_change`，并立刻把 `evaluate_impact` 算出的「受影响的 Reviewer 与变脏草稿」汇报给用户；
4. **交稿前必跑 `run_audit`**：任何未覆盖问题、陈旧草稿或 `cross_reviewer_drift` 未清零前，明确提醒用户而不是假装已完成。

---

## 3. Phase W3：轻量化策略闭环与动态研究反馈引擎

### 3.1 6 类策略驱动（绝不把所有意见都强行变成补实验）

| `strategy_type` | 是否创建本地 `TaskSpec` | 下游流转（兼顾轻量化与严谨性） |
| --- | --- | --- |
| `clarification` | 否 | 绑定 `existing_evidence_refs`（已有表格/原文段落）→ 直接进回复起草 |
| `writing` | 否（默认走 BYOM） | 本地或 Overleaf 修改后 `record_manuscript_change` → 进回复起草 |
| `analysis` | 可选（轻量分析或 BYOE 导入） | 对已有日志/数据做统计分析产出 `Evidence`（不要求 GPU 预算） |
| `experiment` | 可选（本地受控执行 OR BYOE 外部集群跑完导入） | 本地运行走 Protocol Lock + Worktree；外部集群运行走 `record_external_result` 标记 `external_import` |
| `limitation` | 否 | 显式记录 `disposition="limitation_acknowledged"` 与原因 → 诚实披露并可选更新论文 Limitations |
| `mixed` | 按子动作拆解 | 组合「已有证据直答 + 轻量分析 + 措辞修订」 |

**跨 Reviewer 共享任务规则**：同一 `IssueCluster` 绑定一个 `ResponseStrategy` 时，默认共享一个实验/分析任务与同一份 `Evidence`，产出后自动回链到所有关联 Reviewer。

### 3.2 Adaptive Research-to-Rebuttal Loop（核心护城河）

无论新 `Evidence` 来自本机受控运行还是 **BYOE 外部导入**，一旦登记或更新，引擎自动执行四步闭环（完整细节见 [Adaptive Research-to-Rebuttal Loop](adaptive-feedback-loop.md)）：
1. **Cross-issue Impact Analysis**：确定性图遍历定位所有受影响的 Reviewer、Issue、Strategy、ManuscriptChange 与 ResponseBlock；
2. **Evidence-driven Adaptation & Gate 2 分流**：
   - 若新证据 `supports` 原主张且无跨评审冲突：轻量核验放行，不制造多余审批步骤；
   - 若新证据 `weakens` / `refutes` / `inconclusive`：强制进入 **Gate 2** 策略重评估（`StrategyReevaluation`），由人类确认降级主张、转 `limitation` 或追加区分性任务，绝不隐瞒反例；
3. **Downstream Invalidation**：旧策略置 `superseded` 保留历史；受影响论文改动、跨 Reviewer 草稿、旧 `AuditReport` 与旧 `ApprovalRecord` 自动标脏失效；
4. **Cross-Reviewer Consistency Linter**：在 `outer_loop/linters/` 中阻断「只改了 R1 回复却没改同 Cluster 的 R3 回复（`cross_reviewer_drift`）」与「引用陈旧证据/改稿」的草稿。

### 3.3 确定性 `NextAction` 与断点续传

- `controller/next_actions.py::compute_next_actions(projection)` 被 CLI、MCP、Workflow Engine 与极简本地检查台共同复用，只输出研究者当下真正需要做的下一件事（按 `blocker > gate_required > stale_fix > executable > ready_to_submit` 排序），并附带可直接复制执行的 CLI 命令。
- `orchestrator/workflow.py` 支持 `workflow run / resume` 幂等恢复与 `rebuttal digest` 项目进度速览。

---

## 4. W2 / W3 验收与测试清单

- [x] **已安装环境中的接入与粘贴导出验证（W2，非新人计时）**：在空白测试论文仓库中，通过 `rebuttal setup codex` + `rebuttal review import-text` + MCP（`propose_plan` → 人类 Gate 1 `--all-proposed` 确认 → `record_external_result` → `run_audit`）+ `rebuttal export` 跑通全流程，全程无需手工编辑 `.rebuttal/` 内部 JSON/YAML。
- [x] **架构与安全门禁（W2）**：更新 `tests/unit/test_architecture_layers.py`（移除 `assert not (ROOT / "mcp").exists()` 并替换为正向 MCP 分层与隔离检查），确保 `rebuttalflow.mcp` 严格服从 `ALLOWED["mcp"]`、严禁导入 `publisher` 或 `state`、严禁绕过 3 道人类决策门，且移除 `skills/` 后核心 CLI/Controller 零退化。
- [x] **策略多样性与低摩擦流转（W3）**：同一项目内同时跑通 6 类策略与 BYOE/BYOM 逃生口；验证正常支持的 `clarification` / `writing` 不触发冗余 Gate 2 阻断。
- [x] **反例回流与跨 Reviewer 漂移拦截（W3）**：注入影响 R1 与 R3 的 `refutes` / `weakens` 证据，验证 `evaluate_impact` 准确列出两位评审；仅修订 R1 而漏改 R3 时，`run_audit` 必拦截 `cross_reviewer_drift`。
- [x] **崩溃与中断恢复测试（W3）**：共享任务创建及真实 CPU Run 提交后注入中断，连续恢复两次仍各只有一个 Task、Dispatch、Run 与 Evidence；黄金演练另测跨会话恢复。真实模型客户端未作换机测试。
