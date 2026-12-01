# 改进专题 2：一体化工作流引擎与统一接口平面（Phase W2 / W4 / W5 / W6）

> **对应规划章节：** [v0.2 规划 §5, §7, §9 (Phase W2, W4, W5, W6)](../design/integrated-rebuttal-workspace-v0.2.md)  
> **关联现有规范：** [系统架构](../development/architecture.md) · [安全与接口](../development/security-and-interfaces.md) · [审稿与回复外环](../development/review-and-response.md) · [实验与证据内环](../development/experiments-and-evidence.md)

---

## 1. 核心思路：把「碎片命令 + 孤立工具」收敛为「一套工作流 + 一个统一接口平面」

本专题聚焦 RebuttalFlow 升级后的两个最核心工程创新：
1. **一体化状态化工作流（Unified Stateful Workflow）**：以 `ResponseStrategy` 与确定性 `NextAction` 引擎为枢纽，将评审分流、跨 Reviewer 共享任务、实验/分析执行、负面结果回流修订策略、论文改动与跨 Reviewer 回复审计真正串成一个不断线的闭环。
2. **统一接口平面（Unified Interface Plane）**：让 **CLI**、**MCP Server**、**Thin Codex/Claude Skill**、**Local Workspace UI** 以及 **外部 Agent Adapter / 外部平台连接器** 全部围绕同一套 Controller 契约和项目只读视图协同，做到「在哪里发起操作，项目状态都在一处同步」。

---

## 2. 一体化工作流引擎改造（Phase W2 + W4 + W5）

### 2.1 Strategy-to-Task 策略驱动分支（取代仅限 `empirical` 的单一路线）

当前 `orchestrator/workflow.py`（L201–218）只为 `route == "empirical"` 的 Issue 自动创建 `TaskSpec`。升级后改为由已确认的 `ResponseStrategy` 驱动多类型动作：

| `strategy_type` | 是否需要新 `TaskSpec` | 下游工作流动作 |
| --- | --- | --- |
| `clarification` | 否 | 直接绑定 `existing_evidence_refs`（论文原段落/已有表格）→ 进入回复起草上下文 |
| `writing` | 可选（写作修改任务） | 生成 `ManuscriptChange` 提案 → 编译校验 `PaperBuild` → 进入回复起草 |
| `analysis` | 是（`task_type="data_check"` 或 `"theory"`） | 不强制 GPU 预算；对已有数据/日志/公开表格做可复现分析并产出 `Evidence` |
| `experiment` | 是（`task_type="empirical"`） | 走完整 Protocol Lock → Worktree → Coding Agent → Runner → Evidence 校验内环 |
| `limitation` | 否 | 强制记录 `disposition="limitation_acknowledged"` 与边界说明 → 可选同步更新论文 Limitations 章节 → 进入保守回复起草 |
| `mixed` | 按 `required_actions` 拆解 | 允许同一策略组合「已有证据澄清 + 小型分析任务 + 论文措辞修改」 |

**跨 Reviewer 共享任务规则**：
- 当一个 `IssueCluster` 绑定同一 `ResponseStrategy` 时，系统默认生成**一个共享 `TaskSpec`**（`linked_issue_ids` 覆盖该 Cluster 下的全部相关 Issue），并在任务完成产出 `Evidence` 后自动回链至所有关联 Issue 与各自的 `ResponseBlock`。

### 2.2 Adaptive Research-to-Rebuttal Loop（动态研究反馈与策略调整闭环）

这是让整个 Workspace 真正形成闭环的核心机制（完整设计与模型契约见 [Adaptive Research-to-Rebuttal Loop](adaptive-feedback-loop.md)）。每当新 `Evidence` 产出、实验失败/无定论，或 `Claim` 关系发生变化时，编排器强制运行四步反馈回路：

1. **Cross-issue Impact Analysis（跨问题影响分析）**：调用确定性 `analyze_impact()`，自动识别该证据牵动的全部 Reviewer `Issue`、`IssueCluster`、`ResponseStrategy`、`ManuscriptChange` 与 `ResponseBlock`，防止跨 Reviewer 回复出现口径矛盾。
2. **Strategy Re-evaluation（策略重评估）**：将新证据与原策略的 `expected_outcome` 对比，生成结构化 `StrategyReevaluation` 提案（`still_valid | needs_additional_task | needs_strategy_pivot | blocked_needs_human`），判断原策略是否成立、是否需要补新实验或分析。
3. **Evidence-driven Adaptation（证据驱动适配）**：显式区分新证据对原 `Claim` 的作用（`supports | weakens | refutes | inconclusive`）；遇到削弱或推翻原主张的反例时，通过人类确认调整回应方式（如缩小结论范围、转 `limitation` 或补做区分性实验），绝不隐藏负面结果或强行维护原观点。
4. **Downstream Revision & Invalidation（下游修订与级联失效）**：旧策略置为 `superseded` 保留历史，新策略激活；受影响的 `ManuscriptChange`、`ResponseBlock` 标为 `stale`，过期 `AuditReport` 与 `ApprovalRecord` 自动失效并进入 `NextAction` 待修订队列。

### 2.3 确定性 `project_next_actions` 引擎

新增只读决策引擎 `controller/next_actions.py::compute_next_actions(projection) -> ProjectOverview`，被 **CLI、MCP、Workflow Engine、Workspace UI** 共同复用（杜绝四处各写一套状态判断）：

每个 `NextAction` 包含：
- `action_id`: 确定性标识
- `priority`: `blocker | decision_required | executable | review | ready_to_submit`
- `category`: `ingestion | triage_confirm | strategy_propose | strategy_confirm | protocol_approve | dispatch_coding | run_experiment | evidence_verify | impact_review | strategy_reevaluate | strategy_reevaluate_confirm | claim_confirm | manuscript_compile | draft_update | audit | approval_create | submit_preview`
- `title` & `reason`: 面向研究者的人话说明
- `target_ids`: 关联的 `issue_ids` / `strategy_id` / `task_id` / `block_id`
- `cli_command`: 可直接执行的等价 CLI 命令
- `actor_required`: `"human" | "agent" | "system"`

### 2.4 项目级 `workflow run / resume / status` 与 Digest

- 升级 `orchestrator/workflow.py`：
  - 基于 `compute_next_actions()` 推进每个可执行节点，遇到 `actor_required == "human"` 或 `blocker` 时保存干净检查点并暂停（退出码 5）。
  - 每次 `resume` 严格按持久化领域事实幂等对账，不重复派发已完成 Run 或已完成 Dispatch。
- 新增 `rebuttal digest` 项目级汇总升级：不仅包含实验 `morning_digest.md`，还汇总「各 Reviewer 解决进度 / 待人工确认策略 / 正在运行与失败任务 / 陈旧草稿清单 / 下一步行动」。

### 2.5 跨 Reviewer 一致性与完整上下文起草（Phase W4）

- 升级 `outer_loop/drafting/` 上下文打包器：为每位 Reviewer 组装包含「原话 + 已确认策略 + 支持与**反驳**证据 + `ManuscriptChange` diff 摘要 + 其他 Reviewer 对同一 Cluster 的已定稿立场」的完整上下文包。
- 升级 `outer_loop/linters/`：
  - 检测无 `disposition` 或无关联策略的 Issue；
  - 检测引用了 `stale` 证据或过期 `ManuscriptChange`/`PaperBuild` 的 `ResponseBlock`；
  - 检测同一 `IssueCluster` 下对不同 Reviewer 出现相互矛盾的主张陈述（确定性核对关联 Claim 的支持/反驳状态是否一致）。

---

## 3. 统一接口平面设计（Phase W6）

所有外部交互面均位于 **Layer 5**，统一复用 `controller/` 与 `orchestrator/`，共享同一套结构化输入/输出契约与错误码：

| 接口层 | 载体与路径 | 核心职责 | 写权限边界 |
| --- | --- | --- | --- |
| **CLI（稳定 JSON 契约）** | `src/rebuttalflow/cli/` | 人类运维、脚本自动化、离线演练、独立发布入口 | 经 Controller 写入；`submit` 独占调用 `publisher/` |
| **MCP Server（新增）** | `src/rebuttalflow/mcp/` | 让 Codex / Claude Code / 其他兼容客户端以标准工具调用读写项目 | 仅暴露只读查询 + 结构化提案工具；**严禁导入 `publisher/`** |
| **Thin Agent Skill（新增）** | `skills/rebuttalflow/SKILL.md`（或打包分发） | 极薄引导指令：教 Agent 如何发现 `.rebuttal/`、先读状态再提议、遇人类决策门停下询问 | 零状态存储、零业务逻辑复制；删除 Skill 不影响项目完整性 |
| **External Agent Adapters** | `src/rebuttalflow/adapters/` | RebuttalFlow 主动拉起外部 Coding Agent 执行编码/起草/审校子任务 | 隔离环境、白名单命令、零敏感凭证、零直接写状态权限 |
| **Local Workspace UI API** | `website/bridge/`（演进为本地项目服务） | 供前端工作台读取项目全景、时间线与触发受控 Controller 动作 | 仅回环监听 `127.0.0.1`；所有写操作经 Controller 校验 |
| **外部科研平台连接器** | `outer_loop/{ingestion,paper}`, `inner_loop/*`, `publisher/*` | OpenReview 只读同步/独立发布、Git/Worktree、LaTeX/PDF、本地 GPU/CPU Runner、已有结果 YAML 导入 | 明确标明只读/本地/需审批边界，不夸大外部集成 |

### 3.1 版本化 Agent 工具契约（CLI `--json` 与 MCP 1:1 映射）

先收敛出 **16 个核心稳定操作**，严格区分「只读查询」与「受控提案/变更」：

#### 只读查询（Read Operations，无副作用）
1. `project_status` — 项目元信息、各阶段统计、陈旧项数量与健康状态
2. `project_next_actions` — 当前待决策与可执行队列（含优先级与等价 CLI）
3. `list_issues` — 按 Reviewer / Cluster / Status / Disposition / Stale 过滤列出 Issue
4. `get_issue_context` — 单条 Issue 完整上下文（不可变原话、论文位置、关联 Cluster、历史策略、关联 Task/Evidence/Claim/ManuscriptChange/Draft）
5. `list_strategies` / `get_strategy_context` — 查看策略列表与版本演进历史
6. `list_tasks` / `get_task_context` — 任务队列、锁定协议、最近 Dispatch 与 Run 摘要
7. `list_evidence` / `get_evidence_context` — 证据列表、完整性校验报告、表格与关联 Claim
8. `get_manuscript_status` — 当前 Git 提交、已登记 `ManuscriptChange`、`PaperBuild` 与 `.aux` 标签索引
9. `evaluate_evidence_impact` — 运行确定性跨问题影响分析，返回受影响的 Reviewer、Issue、Strategy、ManuscriptChange、ResponseBlock 与潜在跨评审矛盾

#### 受控提案与检查（Proposal & Audit Operations，经 Controller 校验）
10. `propose_triage` — 提交原子 Issue 拆解与初始 `IssueCluster` 提案（强制校验 `original_quote` 与 `source_note_id`）
11. `propose_response_strategy` — 为单 Issue 或 Cluster 提交 `ResponseStrategy` 提案（含版本与 `supersedes_strategy_id`）
12. `propose_strategy_reevaluation` — 基于新证据提交 `StrategyReevaluation` 提案（标注 `claim_impacts`、`verdict` 与可选替代策略/补充任务草案）
13. `create_task_proposal` — 从已确认策略生成 `TaskSpec` 草案（支持多 `linked_issue_ids`）
14. `submit_experiment_result` — 登记外部实验产出或已有结果表格供确定性完整性校验（绝不自动置为 `validated`）
15. `propose_manuscript_change` / `propose_response_update` — 提交论文改动记录或带完整引用与 `expected_version` 的 `ResponseBlock` 更新提案
16. `run_audit` — 运行确定性覆盖率、证据、论文引用、陈旧状态与跨 Reviewer 一致性审计

#### 仅限具名人类执行（Human-Only Gates，MCP 默认不可绕过）
- `confirm_triage` / `confirm_cluster`
- `confirm_strategy` / `reject_strategy` / `confirm_strategy_reevaluation`
- `approve_task_protocol`
- `verify_evidence` / `confirm_claim`
- `create_approval` & `submit`（正式发布仅允许在独立终端/凭证环境中由人类执行）

### 3.2 Thin Skill 设计约束（以 Codex / Claude Code 为一等用户场景）

研究者在论文仓库打开 Codex，输入「开始处理这篇论文的 rebuttal」时，Thin Skill 仅定义固定 5 步交互协议：
1. 检查当前目录是否存在 `.rebuttal/`，若无则询问是否初始化并导入评审；
2. 始终先调用 `project_status` 与 `project_next_actions` 获取真实进度（禁止依赖历史聊天记忆）；
3. 若队首为 `actor_required == "human"`，向用户清晰呈现原文、提案与选项，等待人类决定；
4. 若队首为 `actor_required == "agent"`，拉取对应 `get_*_context` 工具包，生成结构化提案并经 `propose_*` 提交给 Controller 校验；
5. 每轮结束汇报「实际变更了哪些持久化对象」以及「剩余未解决/阻塞项」。

---

## 4. W2 / W4 / W5 / W6 验收与测试清单

- [ ] **策略多样性测试**：同一项目内同时跑通 `clarification`（已有证据直答）、`writing`、`analysis`、`experiment`（跨 Reviewer 共享任务）与 `limitation` 策略，验证不会把所有问题都强行变成实验。
- [ ] **负面结果回流测试**：注入一个 `contradicting` / `inconclusive` 实验结果，验证策略自动转 `needs_revision`、旧草稿标 `stale`、修订策略后项目闭环恢复且负面运行记录完整留存。
- [ ] **架构分层门禁测试**：更新 `tests/unit/test_architecture_layers.py`，将 `rebuttalflow.mcp` 纳入 Layer 5 校验，确保 `mcp` 严禁导入 `publisher` 或直接写入 `.rebuttal/state/`。
- [ ] **Fake Agent + MCP 端到端集成测试**：使用 Fake Agent CLI 与 MCP 客户端跑通「发现项目 → 读上下文 → 提议策略 → 人类确认 → 建共享任务 → 更新回复 → 审计」全流程，且移除 Skill 文件后所有 CLI/Controller 行为完全不受影响。
- [ ] **崩溃与并发故障测试**：在策略提案、共享任务派发、结果回流、草稿注册各阶段注入中断，验证 `workflow resume` 幂等恢复无重复 Run/Dispatch。
