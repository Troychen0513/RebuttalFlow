# RebuttalFlow 项目改进总纲（Integrated Rebuttal Workspace）

> **目标：** 将 RebuttalFlow 从「外部 Harness 编排工具」升级为 **Integrated Rebuttal Workspace（一体化 Rebuttal 集成工作空间）**。  
> **愿景基线：** [RebuttalFlow v0.2 产品与工程规划](../design/integrated-rebuttal-workspace-v0.2.md)（历史底座设计见 [v0.1 原始设计](../design/research-harness-v0.1.md)）。  
> **演进铁律：** **保留现有 File-First 状态内核、Controller 唯一写入口、8 条架构不变量与 Layer 0–5 单向依赖 DAG**（见 [AGENTS.md](../../AGENTS.md) 与 [系统架构](../development/architecture.md)），不推倒重写，而是在其上重塑产品模型、统一接口平面与一体化工作流。

---

## 1. 创新定位升级：从「协议守卫工具」到「统一接口的一体化集成环境」

v0.1 阶段已经验证了底层可靠性机制（事件溯源、Protocol Lock、Worktree 隔离、证据校验、Hash 绑定审批）。下一阶段的核心创新不再是单点机制，而是解决科研 Rebuttal 的**系统级碎片化问题**：

1. **集成环境（Project-Centric Integrated Workspace）**  
   以「一篇论文的一个 Rebuttal 周期（`RebuttalProject`）」作为唯一一等公民容器，替代碎片化的聊天记录、零散脚本和手动文档。评审原话、跨 Reviewer 聚类、回复策略、实验与分析任务、运行归档、证据、主张、论文修改与回复草稿共享同一份持久化项目上下文。
2. **统一接口平面（Unified Interface Plane）**  
   把人、Coding Agent（Codex / Claude Code 等）与外部科研工具（OpenReview / Git / LaTeX / 本地实验运行器 / 已有结果表格）全部收敛到同一套 `Controller + Read Model` 契约之上：
   - 人类用户可在 **CLI** 或 **本地持久化 Workspace UI** 中查看全局进度、决策队列并做人工确认；
   - 外部 Coding Agent 可通过 **结构化 CLI (`--json`)**、**MCP Server** 与 **薄 Skill（Codex / Claude Skill）** 直接在原工作环境里读写项目上下文与提交提案；
   - 后台自动化阶段继续通过 **External Agent Adapters**（子进程沙盒）调度 Codex / Claude Code / Mock / Manual。
3. **一体化闭环与动态研究反馈（Integrated Adaptive Workflow）**  
   将原本偏单向的命令链升级为带动态研究反馈回路（[Adaptive Research-to-Rebuttal Loop](adaptive-feedback-loop.md)）的状态化闭环：不仅执行预先计划，还在新证据产出后自动执行 **Strategy Re-evaluation（策略重评估）→ Evidence-driven Adaptation（证据驱动适配）→ Cross-issue Impact Analysis（跨问题影响分析）→ Downstream Revision & Invalidation（下游修订与级联失效）**，真正打通从评审意见到论文修改与多评审一致回复的完整闭环。

```mermaid
flowchart TB
    subgraph Surfaces["统一接口平面 (Layer 5 & Local UI)"]
        UI["Local Workspace UI\n(website/bridge + Studio 演进)"]
        CLI["CLI (--json 契约)\nrebuttalflow/cli"]
        MCP["MCP Server\nrebuttalflow/mcp (新增)"]
        SKILL["Thin Codex / Claude Skill\n(发现项目 + 调用 CLI/MCP)"]
    end

    subgraph Orchestration["一体化工作流与调度 (Layer 4)"]
        WF["Project Workflow Engine\n(策略分支 / 失败回流 / 断点恢复)"]
        NEXT["Deterministic Next-Action Engine\n(项目全景与待决策队列)"]
        DISP["Agent Dispatcher\n(打包上下文 + 校验提案)"]
    end

    subgraph Connectors["外部能力与领域服务 (Layer 3)"]
        OR["OpenReview / 本地导入\nouter_loop/ingestion"]
        PAPER["Git + LaTeX + Diff\nouter_loop/paper"]
        EXP["Worktree + GPU/CPU Runner\ninner_loop/*"]
        ADAPT["Agent Adapters\nCodex / Claude / Mock / Manual"]
        PUB["Isolated Publisher\npublisher/* (独立权限边界)"]
    end

    subgraph Core["确定性控制与 File-First 内核 (Layer 0-2)"]
        CTRL["Python Controller (唯一写入口)\n+ 依赖失效规则 & 版本校验"]
        STATE[".rebuttal/ File-First State\nevents.jsonl + Snapshots + Artifacts"]
    end

    UI --> CTRL
    CLI --> WF
    CLI --> CTRL
    MCP --> CTRL
    SKILL -.调用.-> MCP
    SKILL -.调用.-> CLI
    WF --> NEXT
    WF --> DISP
    WF --> OR
    WF --> PAPER
    WF --> EXP
    DISP --> ADAPT
    CLI --> PUB
    OR --> CTRL
    PAPER --> CTRL
    EXP --> CTRL
    CTRL --> STATE
```

---

## 2. 现状代码审计与差距矩阵（Phase W0 基线）

以下审计基于当前仓库 `src/rebuttalflow/` 与 `website/` 的真实代码状态（用于防止重复造轮子，并明确每一项改造边界）：

| 能力域 | 现状实现位置 | 当前状态 | 距「集成工作空间」的关键差距 | 对应改造专题 |
| --- | --- | --- | --- | --- |
| **File-First 内核与快照重建** | `state/{workspace,snapshot,event_log,atomic_io,locking}.py` | 已实现 | 需扩展支持 `Cluster` / `ResponseStrategy` / `ManuscriptChange` 与项目清单的向后兼容重放 | [W1 模型与状态](w1-domain-and-state.md) |
| **项目级清单与状态总览** | `models/config.py`、`controller/project.py` | 部分实现 | `config.yaml` 仅含基础配置，`rebuttal status` 只输出各实体状态计数；缺少 `paper_title`、`deadline`、进度摘要与确定性 `next_actions` 列表 | [W1 模型与状态](w1-domain-and-state.md) |
| **Issue 与跨 Reviewer 聚类** | `models/issue.py`、`controller/reviews.py` | 部分实现 | `Issue.cluster` 目前仅是纯字符串字段，无独立 `IssueCluster` 实体，也不支持合并/拆分聚类与显式 `disposition`（处置结论） | [W1 模型与状态](w1-domain-and-state.md) |
| **ResponseStrategy（回复策略）** | `models/issue.py`（仅 `response_strategy: str \| None`） | **缺失** | Triage 只支持 `clarification \| writing \| empirical` 三路路由；缺少一等公民 `ResponseStrategy`（支持 6 类策略、引用已有证据、版本演进与人工确认） | [W1](w1-domain-and-state.md) · [W2](w2-workflow-and-interfaces.md) |
| **策略到任务与共享任务调度** | `orchestrator/workflow.py`（L201–218）、`models/task.py` | 部分实现 | `TaskSpec.linked_issue_ids` 已支持多 Issue 绑定，但 `workflow.py` 仅对 `route == "empirical"` 建任务；缺少对 `analysis` / `writing` / `limitation` 策略的统一驱动与策略确认门 | [W2 工作流与接口](w2-workflow-and-interfaces.md) |
| **动态研究反馈与跨问题影响闭环** | `orchestrator/workflow.py`（L345–368） | **缺失** | 目前 Evidence 被拒或未验证时只硬暂停要求改协议，缺少完整的 **Adaptive Research-to-Rebuttal Loop**（策略重评估、证据驱动适配、跨 Reviewer 影响扩散分析与下游修订/审计级联失效） | [动态反馈闭环](adaptive-feedback-loop.md) · [W2](w2-workflow-and-interfaces.md) |
| **论文改动追踪（ManuscriptChange）** | `models/paper.py`、`outer_loop/paper/`、`models/response.py` | 部分实现 | 已有 `PaperBuild`（Git commit、PDF hash、`.aux` 标签）和 `ResponseBlock.paper_edit_locations`，缺少显式 `ManuscriptChange` 关联 `issue_ids`/`claim_ids`/`diff_ref`/`build_id` | [W1](w1-domain-and-state.md) · [W2](w2-workflow-and-interfaces.md) |
| **级联失效与陈旧状态追踪** | `controller/approval_ctrl.py`、`controller/evidence_ctrl.py` | 部分实现 | 已有审批失效与评审原文 hash 对比；缺少统一的 `stale` 推导规则（如 Evidence/Manuscript 更新后自动将关联 Strategy / ResponseBlock / Audit 标为待复审） | [W1 模型与状态](w1-domain-and-state.md) |
| **统一 Agent 接口（CLI/MCP/Skill）** | `cli/main.py`、`adapters/*` | 部分实现 | CLI 已支持 `--json` 与结构化错误码，但**无 `src/rebuttalflow/mcp/`**，也无内置 **Thin Codex/Claude Skill** 及稳定的项目级 read/propose 工具契约 | [W2 工作流与接口](w2-workflow-and-interfaces.md) |
| **本地集成工作台 UI** | `website/bridge/server.py`、`website/src/components/studio/` | 部分实现 | 当前 `bridge` 为内存临时 `/api/sessions`（仅单次 OpenReview design-only 会话），Studio 为流水线节点画布；需演进为打开本地持久化 `.rebuttal/` 项目的 7 视图工作台 | [W3 工作台与评测](w3-workspace-ui-and-eval.md) |
| **产品叙事、Demo 与对比评测** | `README.md`、`README.zh-CN.md`、`examples/rebuttal_demo/` | 部分实现 | 需补充「跨 Reviewer 共享任务 + 已有证据直答 + 负面结果反转策略」完整演练，以及 Codex+Skill vs. Codex+RebuttalFlow 评测基线与新版 README | [W3 工作台与评测](w3-workspace-ui-and-eval.md) |

---

## 3. 改进专题文档地图

为便于按阶段落地与并行查阅，改进规划拆分为三个聚焦专题（严格遵守 `docs/README.md` 的单一事实来源原则）：

| 专题文档 | 覆盖阶段 | 核心交付 |
| --- | --- | --- |
| [W1：项目中心数据模型、关系与失效规则](w1-domain-and-state.md) | Phase W0 – W1 | `RebuttalProject`、`IssueCluster`、`ResponseStrategy`、`ManuscriptChange`、统一 `stale` 失效推导、事件重放与旧工作区兼容迁移 |
| [W2：一体化工作流引擎与统一接口平面](w2-workflow-and-interfaces.md) | Phase W2, W4, W5, W6 | 策略生成与人工确认、共享任务与 `project_next_actions` 引擎、版本化 CLI JSON 契约、`src/rebuttalflow/mcp/` 与 Thin Codex/Claude Skill |
| [Adaptive Loop：动态研究反馈与策略调整闭环](adaptive-feedback-loop.md) | Phase W2, W4, W5 | **Strategy Re-evaluation**、**Evidence-driven Adaptation**、**Cross-issue Impact Analysis** 与 **Downstream Revision & Invalidation** 完整规范 |
| [W3：持久化工作台 UI、演示与评测体系](w3-workspace-ui-and-eval.md) | Phase W3, W7 | `website/bridge` 持久化项目 API、7 视图工作台（Overview / Reviews / Issues & Strategies / Research / Manuscript / Responses / Audit & Submit）、黄金多评审样例、README 重写与对比评测方案 |

---

## 4. 实施优先级与阶段进度追踪

按照「先打通领域模型与工作流闭环，再上持久工作台与 Agent 原生接入，最后完成评测与发布」的顺序推进：

| 阶段 | 名称 | 优先级 | 状态 | 里程碑验收标准 |
| --- | --- | --- | --- | --- |
| **W0** | 产品契约与代码差距审计 | P0 | **已完成（本文档集）** | 完成代码审计、实体关系定义与 W1–W7 工程改进规范 |
| **W1** | 项目中心数据模型与状态扩展 | P0 | 待开始 | 新增实体入事件日志并可重建；不破坏现有 `.rebuttal/` 迁移与全部已有单测 |
| **W2** | 策略到任务工作流与 Next-Action | P0 | 待开始 | 区分 6 类策略；支持已有证据直答与跨 Reviewer 共享任务；`project next-actions` 可精确计算待决策项 |
| **W3** | 持久化本地工作台 MVP | P1 | 待开始 | 本地工作台直接读写 `.rebuttal/`（所有写操作经 Controller），提供 Overview / Issues / Strategies / Research 只读与受控操作视图 |
| **W4** | 研究结果—论文改动—回复一体化与陈旧检测 | P0/P1 | 待开始 | `ManuscriptChange` 与 `ResponseBlock` 全链关联；上游变更自动标脏下游并被跨 Reviewer 审计拦截 |
| **W5** | 端到端闭环编排与结果回流 | P0 | 待开始 | `workflow run/resume` 支持策略门控、负面/不确定结果回流修订策略、崩溃恢复与项目 Digest |
| **W6** | Agent 原生集成（MCP + Thin Skill + CLI 契约） | P1 | 待开始 | 在 Codex / Claude Code 中无需粘贴全量评审即可发现项目、读取上下文、提交提案并受 Controller 校验 |
| **W7** | 完整 Demo、对比评测与发布打磨 | P0/P1 | 待开始 | 完成「结果反转策略」完整演练、Codex+Skill 对比评测与面向用户价值的新版 README |

---

## 5. 改造期间不可违背的工程纪律

1. **禁止破坏现有测试门禁**：每个 Phase 合并前必须通过 `pytest -q`、`ruff check .`、`mypy src` 以及 `tests/unit/test_architecture_layers.py`。
2. **禁止引入第二事实源**：无论是 MCP Server 还是本地 Web 工作台，都必须是 `.rebuttal/` 的只读视图 + Controller 写调用客户端，严禁新增 SQLite/浏览器本地数据库作为权威存储。
3. **禁止在 `models/` 引入 IO，禁止跨层调用**：`mcp/` 与 `bridge` 属于 Layer 5，只能调用 `controller/`、`orchestrator/` 与只读服务层；`publisher/` 依然保持物理/权限隔离，只能通过显式人工审批后触发。
4. **保持 CLI-First 完整可用性**：任何在 Web 工作台或 MCP 中新增的核心操作，都必须同时具备对应的确定性 CLI 命令（含 `--json` 与 `--dry-run`）。
5. **先更新对应 `docs/development/` 契约再改核心 Schema**：一旦进入具体 Phase 的编码，按 `AGENTS.md` 的 Spec-Driven Loop 将定稿后的 Schema 与状态机同步回 `docs/development/` 对应专题规范，保持 SSOT。
