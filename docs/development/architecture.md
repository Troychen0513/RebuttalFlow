# 系统架构与 Python 工程结构

> **对应原设计稿章节：** 第 1、2、10、12 章  
> **适用对象：** 架构师、所有模块开发者、Coding Agent

---

## 1. 系统边界与定位

**RebuttalFlow = An External Research Workflow Orchestration Framework**。它是一个独立于 Claude Code、Codex 等现有 Coding Agent 的**外部科研工作流编排框架**：

- **不是新的 Coding Agent**：不内嵌 `openai` / `anthropic` 等 LLM SDK，不重造文件编辑、终端工具循环或聊天界面。
- **不是松散的 Skill / Prompt 集合**：不寄希望于 Agent 自觉遵守长篇提示词，而是用确定性 Python 代码强制执行状态机、协议锁、路径守卫、GPU 预算、证据校验和审批门。
- **是外部编排与管理框架**：由 RebuttalFlow 组织科研工作流阶段，通过可插拔的 **External Agent Adapter** 在隔离工作区与受限环境下拉起（dispatch）、监控并回收现有的 Coding Agent（如 Claude Code CLI、Codex CLI 等），对其产出做确定性校验后再推进工作流；同时，被调度的外部 Agent（或交互式会话中的 Agent）也可通过 CLI 与未来的 MCP 适配层读取只读上下文或提交结构化提案。

### 1.1 四方职责边界

- **Orchestration & Deterministic Control Plane（RebuttalFlow 负责）**：工作流编排与暂停/恢复、外部 Agent 调度与环境隔离、工作区初始化、文件锁与原子写入、事件日志与状态机校验、审稿数据快照、实验协议锁定（Protocol Lock）、Git Worktree 隔离、本地 GPU 调度与资源回收、Evidence 完整性校验、确定性 Linter、人工审批门与独立 Publisher。
- **External Agent Adapters（可插拔适配层）**：将标准化的任务指令、只读上下文包与输出 Schema 契约翻译为具体 Coding Agent CLI 的子进程调用（`ClaudeCodeAdapter`、`CodexAdapter`、`MockAgentAdapter`、`ManualHandoffAdapter`），并在超时或越界时终止整个进程组。
- **External Coding Agents（被调度的认知 Worker）**：Claude Code / Codex 等现有 Agent 负责阅读审稿意见并提议原子 Issue 拆解与聚类、在指定 Worktree 中编写实验代码与工程修复、解释实验结果、起草 Rebuttal 与论文修改、扮演 Critic 提出审查建议。
- **人类（高影响决策与最终授权）**：确认 Triage 结果、审批实验协议或协议变更、确认关键 Evidence 与 Claim 映射、审阅论文 diff 与最终 PDF、签发绑定内容 Hash 的发布审批。

### 1.2 v1 非目标（开发红线）

开发期间不得为以下需求增加复杂度：
- 在 RebuttalFlow 内嵌 LLM SDK 或自研新的 Coding Agent 运行时。
- 自主决定研究方向或自动修改评价指标/方法定义。
- 多个 Agent 无约束自由协商的复杂 MAS 框架（v1 通过确定性工作流编排器按阶段调度不同角色的外部 Coding Agent，例如用 Claude Code 做 Triage/Critic、Codex 做实验编码，或统一使用同一个 Agent CLI）。
- 分布式 GPU 集群调度、Redis/Kafka/K8s 或中心数据库。
- 重型全栈 Web 后端、将核心状态迁入前端运行时或复杂 TUI；独立静态展示站与可选本机回环桥接层的边界见根目录 `AGENTS.md`。
- 绕过人工审批自动发布到 OpenReview。

---

## 2. 双环架构与六层逻辑视图

系统由 **外环（Review & Response Loop）** 与 **内环（Experiment & Evidence Loop）** 组成，通过 `Task` 和 `Evidence` 两个契约实体衔接：

```text
+-------------------------------------------------------------------+
|  L6: HITL Approval Gate & Isolated Publisher  (独立权限边界)        |
+-------------------------------------------------------------------+
|  Interface Layer (Layer 5): Python CLI (Typer) | [MCP Adapter]    |
+-------------------------------------------------------------------+
|  Orchestrator Layer (Layer 4): Workflow Engine & Agent Dispatch   |
|  - Stage Scheduling / Pause-at-HITL / Resume / Bounded Repair     |
+-----------------------+-----------------------+-------------------+
|  Outer Loop (L1,2,5)  |  Inner Loop (L3,L4)   |  Agent Adapters   |
|  - Review Ingestion   |  - Protocol Lock      |  (Layer 3D)       |
|  - Triage & Planning  |  - Worktree & GPU     |  - ClaudeCode CLI |
|  - Paper / Drafting   |  - Experiment Runner  |  - Codex CLI      |
|  - Det. Linters       |  - Evidence Validator |  - Mock / Manual  |
+-----------------------+-----------------------+-------------------+
|  Controller Layer (Layer 2): 唯一状态写入者、锁、预算、审计事件       |
+-------------------------------------------------------------------+
|  State Kernel (Layer 1): File-First (events.jsonl / JSON / YAML)  |
+-------------------------------------------------------------------+
|  Domain Models (Layer 0): Pure Pydantic v2 Schemas (无 IO)        |
+-------------------------------------------------------------------+
```

### 六个逻辑层职责映射

| 层级 | 模块名称 | 核心职责 | 状态写权限 |
| --- | --- | --- | --- |
| **L1** | Review Ingestion | OpenReview 只读拉取、原始快照、增量去重与变更追踪 | 通过 Controller 写入快照元数据 |
| **L2** | Triage & Planning | 原子 Issue 拆解、跨 Reviewer 聚类、三路路由与 Task 草案 | 仅提交提议，由 Controller 落盘 |
| **L3** | Execution Engines | 写作/理论工作流；实验协议锁、Worktree、GPU 调度与运行 | Runner 通过 Controller 更新 Run 状态 |
| **L4** | Evidence Management | Execution / Evidence / Claim 三层校验、统计汇总与表格生成 | 登记 `raw` Evidence；验证通过后更新状态 |
| **L5** | Response Synthesis & Audit | 论文修改与编译、Author/Critic 审校、确定性 Linter 与 Audit 报告 | 仅写入 `drafts/` 与 `audits/` |
| **L6** | HITL & Publisher | 人工审批记录、内容 Hash 绑定、独立凭证环境下的正式发布 | Publisher 独占正式发布写入 |

---

## 3. Agent 与 Controller 的职责边界

为防止 Agent 绕过约束破坏状态一致性，系统强制采用 **「Agent 提议 + Controller 裁决」** 模式：

| 角色 / 组件 | 允许的操作 | 严格禁止的操作 |
| --- | --- | --- |
| **Review / Planner Agent** | 读取 `raw_reviews/` 与论文，输出符合 Schema 的 Issue/Task 草案 | 直接编辑 `state/*.json` 或 `events.jsonl` |
| **Coding Agent** | 在指定 Task 的 Git Worktree 内修改白名单路径下的代码 | 修改主分支代码、修改锁定后的协议核心字段、直接争抢 GPU |
| **Evidence Agent** | 读取 `runs/` 产物，生成解释文本与 Claim 映射建议 | 自行将 Evidence 标为 `validated`、删除或隐藏失败 Run |
| **Author / Critic Agent** | 起草 `drafts/`、修改论文工作分支、输出审查意见 | 宣称未完成实验已完成、直接调用 OpenReview 写接口 |
| **Python Controller** | 校验 Schema 与状态转移、获取文件锁、追加事件、原子更新快照、检查预算 | 替代人工做学术判断或绕过审批门 |
| **Isolated Publisher** | 校验审批 Token 与内容 Hash 后执行 OpenReview 写入并记录回执 | 在未校验或 Hash 不一致时写入；将凭证暴露给 Agent 进程 |

---

## 4. Python 工程目录结构规范

采用标准 `src/` 布局，确保可打包安装、模块边界清晰、测试隔离彻底。

```text
RebuttalFlow/
├── pyproject.toml                  # 依赖、Python >=3.11、ruff/mypy/pytest 配置、CLI 入口
├── AGENTS.md                       # Harness 开发总入口
├── docs/                           # 本套设计与开发规范文档
├── examples/                       # 离线演练与公开审计样例
├── website/                        # 双语静态展示工作台，与核心 Python 包独立
│   └── bridge/                     # 可选本机回环桥接层，仅绑定 127.0.0.1
├── src/
│   └── rebuttalflow/
│       ├── __init__.py
│       ├── models/                 # [Layer 0] 纯 Pydantic v2 数据模型与枚举（无 IO）
│       │   ├── approval.py
│       │   ├── audit.py
│       │   ├── author_review.py
│       │   ├── claim.py
│       │   ├── config.py
│       │   ├── dispatch.py
│       │   ├── events.py
│       │   ├── evidence.py
│       │   ├── issue.py
│       │   ├── paper.py
│       │   ├── rehearsal.py
│       │   ├── response.py
│       │   ├── response_evidence.py
│       │   ├── review.py
│       │   ├── run.py
│       │   ├── task.py
│       │   └── workflow.py
│       ├── state/                  # [Layer 1] File-First 存储、锁、原子写入、状态机、事件重放
│       │   ├── atomic_io.py        # 临时文件 + fsync + os.replace 原子读写
│       │   ├── errors.py
│       │   ├── event_log.py        # events.jsonl 只追加读写与校验
│       │   ├── experiment.py
│       │   ├── locking.py          # filelock 封装与超时策略
│       │   ├── machines.py         # 各实体状态机定义与转移守卫
│       │   ├── outer.py
│       │   ├── research.py
│       │   ├── snapshot.py         # state/*.json 快照读写与从事件日志重建
│       │   └── workspace.py        # .rebuttal/ 目录布局解析与初始化
│       ├── controller/             # [Layer 2] 核心业务控制器（唯一状态写入口）
│       │   ├── approval_ctrl.py    # 审批单生成、Hash 绑定与失效校验
│       │   ├── artifacts.py
│       │   ├── author_routes.py
│       │   ├── evidence_ctrl.py    # Evidence 登记、验证流转与 Claim 映射
│       │   ├── experiment_files.py
│       │   ├── issue_ctrl.py       # Issue 创建、流转、关联与人工确认
│       │   ├── paper_ctrl.py
│       │   ├── project.py          # init / status / config validate
│       │   ├── research_files.py
│       │   ├── responses.py
│       │   ├── reviews.py
│       │   ├── run_ctrl.py         # Run 生命周期登记与 Manifest 写入
│       │   ├── task_ctrl.py        # Task 创建、Protocol Hash/Lock、审批状态
│       │   └── workflow_ctrl.py
│       ├── outer_loop/             # [Layer 3A] 外环服务
│       │   ├── ingestion/          # OpenReview 只读适配器、快照、增量 diff
│       │   ├── triage/             # Triage 契约、聚类、三路路由辅助
│       │   ├── paper/              # LaTeX 编译、latexdiff、PDF hash、引用解析
│       │   ├── drafting/           # Author/Critic 上下文组装与草稿管理
│       │   └── linters/            # 确定性检查（字数、覆盖率、引用、匿名性、一致性）
│       ├── inner_loop/             # [Layer 3B] 内环实验与证据引擎
│       │   ├── protocol/           # Protocol Lock、敏感路径 diff 检查、版本升级
│       │   ├── isolation/          # Git Worktree 创建/清理、运行环境与目录隔离
│       │   ├── scheduler/          # 本地任务队列、nvidia-smi 探测、GPU 锁与预算控制
│       │   ├── runner/             # subprocess 执行、超时/OOM 识别、日志归档、重试策略
│       │   ├── evidence/           # 完整性验证、统计汇总、Markdown/LaTeX 表格生成
│       │   └── digest/             # Morning Digest 汇总报告生成
│       ├── publisher/              # [Layer 3C] 独立发布服务（物理/进程权限隔离）
│       │   ├── transport.py        # 独立凭证环境中的 OpenReview 写入传输
│       │   └── verifier.py         # 审批单、Hash、字数、目标 Forum 预检
│       ├── adapters/               # [Layer 3D] 外部 Coding Agent 适配层（纯子进程契约，无 LLM SDK）
│       │   ├── agents.py
│       │   ├── author_review.py
│       │   ├── claude_json.py
│       │   ├── codex_json.py
│       │   ├── process.py
│       │   ├── proposal_session.py
│       │   └── rehearsal.py
│       ├── orchestrator/           # [Layer 4] 科研工作流编排引擎（调度外部 Agent、暂停/恢复、受控修复）
│       │   ├── agent_demo.py
│       │   ├── author_forum.py
│       │   ├── demo_comments.json  # 离线演练评论数据
│       │   ├── dispatcher.py       # 打包上下文 -> 调用 AgentAdapter -> 归档 DispatchRecord -> 确定性校验
│       │   ├── proposals.py
│       │   ├── review_flow.py
│       │   ├── task_flow.py        # 内环编排：Worktree -> Coding Agent -> Guard -> Run -> 有界修复
│       │   └── workflow.py         # 端到端阶段编排、HITL 暂停门与断点恢复（Phase 3+）
│       └── cli/                    # [Layer 5] Typer CLI 入口（薄壳，不含业务逻辑）
│           ├── common.py
│           ├── demo_cmd.py
│           ├── draft_cmd.py
│           ├── evidence_cmd.py
│           ├── issue_cmd.py
│           ├── main.py
│           ├── paper_cmd.py
│           ├── publish_cmd.py
│           ├── review_cmd.py
│           ├── task_cmd.py
│           └── workflow_cmd.py     # 编排与外部 Agent 调度命令
└── tests/
    ├── unit/                       # 按子包镜像的单元测试
    ├── integration/                # Mock OpenReview / Mock Agent CLI / Toy Experiment / LaTeX 集成测试
    ├── fault_injection/            # 崩溃、并发锁、断电、篡改协议、Agent 超时/越权、过期审批测试
    └── fixtures/                   # 脱敏审稿样本、Toy 实验脚本、Fake Agent 脚本、Mock LaTeX 项目
```

`rebuttalflow.mcp` 为 Phase 4+ 预留分层名；在未正式实现前不创建空包，参见 `tests/unit/test_architecture_layers.py`。
目录树省略子包的 `__init__.py` 及内外环子包内部文件；所有一级子包与上面逐文件展开的七个包由 `test_architecture_doc_matches_package_layout()` 双向校验。

---

## 5. 模块依赖分层红线（Architecture DAG）

为保证系统可测试、可演进，所有 Python import 必须严格服从单向依赖（可在 CI 中通过静态检查强制执行）：

```text
Layer 5 (cli, mcp)
   │
   ▼
Layer 4 (orchestrator)
   │
   ▼
Layer 3 (outer_loop, inner_loop, publisher, adapters)
   │
   ▼
Layer 2 (controller)
   │
   ▼
Layer 1 (state)
   │
   ▼
Layer 0 (models)
```

### 强制规则

1. `models/` **禁止** 依赖任何其他内部包，且 **禁止** 执行磁盘 IO、网络请求或子进程调用。
2. `state/` 只能依赖 `models/`，负责通用持久化、锁和状态机，不包含特定会议或实验业务逻辑。
3. `controller/` 依赖 `state/` 和 `models/`，是唯一允许调用 `event_log` 和 `snapshot` 写接口的层。
4. `adapters/` 只能依赖 `models/`（及标准库 `subprocess`），负责外部 Coding Agent CLI 的安全拉起与回收，**禁止**导入 `state/`、`controller/`、`publisher/` 或任何 LLM SDK。
5. `outer_loop/` 与 `inner_loop/` 彼此之间 **禁止直接相互导入**，二者只能依赖 `controller/` 和 `models/`。
6. `orchestrator/` 依赖 `controller/`、`models/`、`adapters/`、`outer_loop/`、`inner_loop/`，负责跨阶段工作流组织、外部 Agent 派发与受控循环，**严禁导入 `publisher/`**。
7. `publisher/` **禁止** 被 `outer_loop/`、`inner_loop/`、`adapters/`、`orchestrator/` 或 `mcp/` 导入；仅 `cli/` 的 `submit` 命令可调用 `publisher/`。
8. `cli/` 与未来的 `mcp/` 只能做参数解析、调用 `orchestrator/`、`controller/` 或服务层、格式化输出（支持 `--json` 与 `--dry-run`），**禁止**在 CLI 层编写业务判断或直接写文件。

---

## 6. 面向 Phase 5 & 6 的扩展预留

虽然 v1 只交付本地 Rebuttal 工具，但架构上必须提前保留以下低成本抽象点，避免未来推倒重来：

1. **Claim 一等实体**：在 `models/claim.py` 和 `.rebuttal/claims/` 中预留轻量结构，支撑 Phase 5 从「审稿驱动」演进为「Claim 驱动」。
2. **Execution Backend 抽象接口**：`inner_loop/scheduler/` 与 `runner/` 通过 `Protocol`（Python `typing.Protocol`）定义调度与执行接口，v1 仅提供 `LocalGPUBackend`，未来可扩展 Slurm / 云端集群。
3. **Review Source 抽象接口**：`outer_loop/ingestion/` 通过 `ReviewSource` 协议隔离 OpenReview API，未来可接入本地 Markdown/PDF 导入或其他投稿平台。
4. **Workflow Plugin 边界**：`rebuttalflow` 核心内核（`models` + `state` + `controller` + `inner_loop`）与 Rebuttal 专属逻辑（`outer_loop` + `publisher`）物理分包，为 Phase 6 抽象为通用 Research Harness 奠定基础。
