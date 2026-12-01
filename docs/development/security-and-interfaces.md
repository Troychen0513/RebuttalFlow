# 安全边界、人工审批与接口契约

> **对应原设计稿章节：** 第 9、11 章  
> **对应代码包：** `rebuttalflow.controller.approval_ctrl`、`rebuttalflow.publisher`、`rebuttalflow.cli`、`rebuttalflow.mcp`

---

## 1. 安全威胁模型与防护边界

RebuttalFlow 处理的审稿意见、第三方代码仓库、外部 PDF 与文档均为 **不可信输入（Untrusted Data）**。

| 威胁场景 | 潜在后果 | 强制架构防护 |
| --- | --- | --- |
| 审稿意见内嵌 Prompt Injection | 诱导 Agent 泄露凭证、修改系统配置或执行危险命令 | 外部文本严格作为数据隔离；调度外部 Agent 子进程前清洗敏感环境变量；工具调用实施 allowlist |
| Agent 绕过流程直接发布 | 误发半成品、泄露匿名信息或违背作者意图 | 读写权限物理/环境分离；`orchestrator`/`adapters` 严禁导入 `publisher`；Publisher 仅接受绑定内容 Hash 的一次性人工审批 |
| 审批后内容或 PDF 被二次篡改 | 实际提交内容与人类审阅内容不一致 | `ApprovalRecord` 强绑定 `content_hash` + `pdf_hash`，任意 1 字节变动即失效 |
| 被调度的外部 Agent 越权改代码或失控挂起 | 破坏主分支、篡改实验协议或无限消耗算力 | 独立 Worktree CWD、`allowed_edit_paths` 与 `sensitive_paths` 后置 `git diff` 守卫、进程组超时强制终止（`os.killpg`） |

### 1.1 外部 Coding Agent 调度安全规范（`adapters/`）
RebuttalFlow 拉起 Claude Code / Codex 等外部 Agent 子进程时，必须强制执行以下边界：
1. **可执行文件白名单**：只允许调用 `config.yaml` 中显式配置或内置适配器声明的命令，拒绝 shell 拼接注入（`shell=False`，参数数组传递）。
2. **环境变量脱敏（Env Scrubbing）**：子进程启动前主动剥离 `OPENREVIEW_*`、`GITHUB_TOKEN` 等敏感凭证变量（可配置黑名单/白名单），确保外部 Agent 无法窃取发布权限。
3. **目录与超时约束**：编码/修复角色强制在独立 Worktree 目录启动；只读角色（Triage / Critic）不授予主代码库写目录；超时立即 `SIGTERM → SIGKILL` 整个进程组。
4. **不可信产出校验**：外部 Agent 退出后，其产生的文件与 `git diff` 必须经过 Pydantic Schema / Protocol Lock / Sensitive Path Guard 校验，校验失败记录为 `rejected_by_guard` 并转入 `needs_human_review`。

私有审稿入口 `review codex` / `review claude` 将审稿快照和获准接收数据的 Agent 一同锁定；旧有授权仅适用于 Codex。换 Agent 必须创建新的私有工作区并重新确认。两个入口只允许结构化提案与本地发布预检。Claude Code 提案在 macOS 沙箱里的空目录执行，关闭工具和外部配置，不读取宿主登录文件；只接收明确提供的 Claude 凭证，不继承 OpenReview 凭证。

---

## 2. 人工审批门（HITL Approval Gates）

底层控制面守住 4 类高影响边界（均写入 `events.jsonl`）；在 v0.2 轻量化工作空间体验中，这 4 类边界折叠为 **3 道自然决策门**，降低审批疲劳而不放松任何底线：

1. **Gate 1 — 批量计划确认（覆盖 Triage 确认 + 策略/协议计划）**：通过 `rebuttal plan confirm` 原子确认原子 Issue 拆解、`IssueCluster`、`ResponseStrategy`（以及高成本实验的 `Protocol Lock` / `protocol_version` 升级）。
2. **Gate 2 — 异常证据与策略转向确认（覆盖关键/负面 Evidence 采纳）**：常规 `supports` 且无跨评审冲突的结果低打扰放行；当新证据（含 BYOE 外部导入）为 `weakens` / `refutes` / `inconclusive` 或引发跨 Reviewer 影响时，必须由具名人类经 `rebuttal adapt confirm` 拍板。
3. **Gate 3 — 正式发布审批门（强约束）**：生成 `.rebuttal/approvals/approval_<id>.json`，绑定确切正文与 PDF Hash。

### 发布审批校验规则（`approval_ctrl.py`）
- 创建审批单前，必须检查最新 `audit_report` 中 **无任何 `FAIL` 项**。
- 审批单必须固化：
  - `target_forum` 与 `target_note_type`（如 Official Comment / Rebuttal）
  - `content_hash`（待发布文本的规范化 `sha256`）
  - `pdf_hash`（若涉及论文更新，当前编译 PDF 的 `sha256`）
  - `approved_by`、`approved_at`、`expires_at`、`used: false`
- 任何对 `drafts/` 或论文 PDF 的重新生成，若导致 Hash 变化，Controller 必须将对应审批标记为失效，相关 Issue 回退至 `drafted`。

---

## 3. 独立 Publisher Service（`rebuttalflow.publisher`）

> **阶段策略**：Phase 1–3 **完全不启用自动发布**，仅提供 `rebuttal preview` 本地预览供人工复制提交；Phase 4 在完成权限隔离与故障测试后才单独启用 Publisher。

### 3.1 凭证隔离
- Agent 运行环境只允许读取只读配置（如公开 Forum 拉取）。
- Publisher 所需的 OpenReview 写入凭证必须通过独立环境变量或本机密钥管理器在**人类触发的独立进程**中注入，严禁持久化在项目仓库、`.rebuttal/` 或 Agent 可读的配置文件中。

### 3.2 发布前强校验清单（`verifier.py`）
执行 `rebuttal submit --approval <id>` 时，Publisher 必须按顺序通过全部检查，任一失败立即中止且返回非零退出码：
1. 审批单存在、`used == false`、未过期（`now < expires_at`）。
2. 重新计算本地待发布草稿与 PDF 的 `sha256`，与审批单中的 `content_hash` / `pdf_hash` **逐位一致**。
3. 目标 `forum_id`、`invitation` 与 `target_reviewer` 与会议配置匹配。
4. 再次校验字符限制，防止边界截断。
5. 默认支持 `--dry-run`，打印完整即将提交的 payload 而不发起写请求。

### 3.3 幂等与提交回执
- 写入前检查本地事件日志，防止重复提交同一审批单。
- OpenReview API 返回成功后，立即将审批单标记为 `used: true`，保存平台返回的 `note_id`、提交时间戳与内容快照至 `approvals/` 与 `events.jsonl`。
- 若网络超时或返回异常，**严禁乐观标记为 `submitted`**，应标记为 `needs_human_review` 并提示人工核对线上状态。

---

## 4. Python CLI 接口规范（`rebuttalflow.cli`）

第一版以 **Typer CLI** 为唯一对外交互面，所有命令遵循以下统一契约：

- **全局选项**：
  - `--project-dir <path>`（默认当前目录）
  - `--json`（机器可读的结构化 JSON 输出，方便 Coding Agent 解析）
  - `--dry-run`（只读预览，不产生状态变更、资源消耗或外部写入）
- **标准退出码**：
  - `0`：成功
  - `1`：一般运行错误
  - `2`：参数或 Schema 校验失败
  - `3`：状态转移非法或锁竞争超时
  - `4`：Linter / Evidence 验证未通过
  - `5`：需要人工审批（HITL Gate 阻断）

### 命令树规范

| 分组 | 命令 | 说明 | 支持 `--dry-run` |
| --- | --- | --- | --- |
| **项目** | `rebuttal init` | 初始化 `.rebuttal/` 工作区与默认 `config.yaml` | 是 |
| | `rebuttal config validate` | 校验 `config.yaml` Schema 与路径有效性 | 只读 |
| | `rebuttal status` | 展示 Issue/Task/Run/Evidence 全局进度 | 只读 |
| | `rebuttal state rebuild` | 从 `events.jsonl` 重建 `state/*.json` 快照 | 是 |
| **审稿** | `rebuttal review fetch` | 只读拉取 OpenReview 审稿与讨论并保存原始快照 | 是 |
| | `rebuttal review diff` | 对比最新两次快照的新增/编辑/删除变化 | 只读 |
| | `rebuttal review show` | 查看原始审稿文本（区分于 Agent 总结） | 只读 |
| **Issue** | `rebuttal issue list` | 列出 Issue（支持按 status/type/cluster/reviewer 过滤） | 只读 |
| | `rebuttal issue show <id>` | 展示单个 Issue 详情、原文、关联 Task 与 Evidence | 只读 |
| | `rebuttal issue triage` | 导入/校验 Agent 产出的结构化 Triage 草案并落盘 | 是 |
| | `rebuttal issue confirm <id>` | 人工确认 Issue 拆解与路由策略 | 是 |
| **Task** | `rebuttal task create <issue_id>` | 基于 Issue 生成结构化 `task_spec.yaml` 草案 | 是 |
| | `rebuttal task validate <task_id>` | 校验 `task_spec.yaml` Schema 与敏感路径规则 | 只读 |
| | `rebuttal task approve <task_id>` | 人工批准并锁定协议（计算 `protocol_hash`） | 是 |
| | `rebuttal task dispatch <task_id>` | 通过 `AgentAdapter` 调度外部 Coding Agent（如 Claude Code / Codex）在独立 Worktree 中实现或修复实验代码，并执行 diff 守卫 | 是 |
| | `rebuttal task run <task_id>` | 将锁定后的 Task 提交至本地队列/调度器执行（可选 `--with-repair` 在允许工程错误时触发有界 Agent 修复） | 是 |
| | `rebuttal task stop <task_id>` | 安全中止运行中的进程组并释放 GPU 锁 | 是 |
| | `rebuttal digest` | 生成 `.rebuttal/reports/morning_digest.md` 运行摘要 | 只读 |
| **编排** | `rebuttal agent list` | 查看已配置的外部 Agent 适配器与可用性探测 | 只读 |
| | `rebuttal workflow run / resume` | （Phase 3+）按工作流阶段自动调度外环/内环与外部 Agent，遇 HITL 审批门暂停并支持断点恢复 | 是 |
| **Evidence** | `rebuttal evidence list` | 列出所有 Evidence 及其验证状态 | 只读 |
| | `rebuttal evidence validate <task_id>` | 聚合 Runs 执行确定性验证并生成表格 | 是 |
| | `rebuttal evidence show <eid>` | 查看指标汇总、来源 Run 与验证报告 | 只读 |
| **回复与审计** | `rebuttal paper compile` | 编译 LaTeX、提取 `.aux` 索引并计算 `pdf_hash` | 是 |
| | `rebuttal draft generate` | 组装上下文或校验保存回复草稿 | 是 |
| | `rebuttal draft audit` / `rebuttal audit` | 运行全部确定性 Linter 并输出 `audit_report.md` | 只读 |
| | `rebuttal draft evidence-audit --reviews FILE --results FILE --draft FILE` | 不建工作区；输出已有结果的 Markdown 核对表（全局 `--json` 改为 JSON）。无未通过主张和未关联摘录时退出 0，否则退出 4。仅输出报告，不联网或发布。 | 只读 |
| | `rebuttal preview` | 生成人工审阅与复制提交用的完整预览包 | 只读 |
| **工作空间（W1/W2）** | `rebuttal project show / update / migrate` | 查看/更新项目清单元数据，或平滑迁移旧工作区 | 是 |
| | `rebuttal plan confirm` | Gate 1 批量确认 Issue / Cluster / Strategy（`--file` 或 `--all-proposed`） | 是 |
| | `rebuttal cluster / strategy / manuscript / adapt ...` | 聚类、6 类策略、BYOM 论文改动同步（`manuscript sync`）与 Gate 2 适应性转向（`adapt propose/confirm`） | 是 |
| | `rebuttal evidence import` | BYOE 导入外部实验结果（CSV/JSON/Markdown + SHA-256，显式标明 `external_import`） | 是 |
| | `rebuttal impact` / `rebuttal stale` / `rebuttal next` | 纯确定性跨 Reviewer 影响分析、陈旧检测与下一步待办队列 | 只读 |
| | `rebuttal setup` / `rebuttal mcp serve` / `rebuttal export` | 一键配置 Codex/Claude MCP+Skill、启动 stdio MCP Server、导出 OpenReview 粘贴就绪回复 | 是 |
| **发布** | `rebuttal approval create` | 校验 Audit 通过后生成绑定 Hash 的审批单 | 是 |
| | `rebuttal submit --approval <aid>` | 通过独立 Publisher 执行 OpenReview 正式写入 | 是（Phase 4） |

---

## 5. MCP Adapter 契约与安全边界（Layer 5，Phase W2）

`rebuttalflow.mcp`（入口 `rebuttal mcp serve`，采用标准 stdio JSON-RPC 2.0，零重型外部依赖）薄封装以下 **12 个紧凑工具**，统一复用 `controller/`、`orchestrator/`、`outer_loop/` 与 `inner_loop/`（完整参数与 CLI 映射见 [W2 原生接口与闭环](../improvement/w2-workflow-and-interfaces.md#21-紧凑的-12-个核心工具契约mcp-与-cli---json-11-映射)）：

- **只读工具（5 个）**：`project_status`（含 `next_actions` 与陈旧计数）、`list_issues`、`get_context`、`get_manuscript_status`、`evaluate_impact`
- **受控提案与外部导入工具（6 个）**：`propose_plan`、`record_external_result`（BYOE）、`record_manuscript_change`（BYOM）、`create_or_update_task`、`propose_adaptation`、`propose_response_update`
- **确定性审计工具（1 个）**：`run_audit`

**安全红线**：`rebuttalflow.mcp` 严格遵守 `tests/unit/test_architecture_layers.py` 中 `ALLOWED["mcp"]` 依赖规则——严禁导入 `publisher/` 或直接导入 `state/`，严禁暴露任意 Shell、无锁 GPU 访问、Gate 1/2/3 人类确认绕过或 OpenReview 写入接口。
