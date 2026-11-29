# 01. 系统总体架构与 Python 工程结构规范

> **对应原设计稿章节：** 第 1、2、10、12 章  
> **适用对象：** 架构师、所有模块开发者、Coding Agent

---

## 1. 系统边界与定位

RebuttalFlow 是一个本地运行、可由 Coding Agent（如 Claude Code / Cursor 等）或人类通过 CLI 驱动的 **Python Research Harness**。

### 1.1 明确边界

- **Harness 负责（确定性基础设施）**：工作区初始化、文件锁与原子写入、事件日志与状态机校验、审稿数据快照、实验协议锁定（Protocol Lock）、Git Worktree 隔离、本地 GPU 调度与资源回收、Evidence 完整性校验、确定性 Linter、人工审批门与独立 Publisher。
- **Agent 负责（认知与提议层）**：阅读审稿意见并提议原子 Issue 拆解、聚类与响应策略；编写实验脚本与工程修复；解释实验结果；起草 Rebuttal 与论文修改；扮演 Critic 提出审查建议。
- **人类负责（高影响决策与最终授权）**：确认 Triage 结果、审批实验协议或协议变更、确认关键 Evidence 与 Claim 映射、审阅论文 diff 与最终 PDF、签发绑定内容 Hash 的发布审批。

### 1.2 v1 非目标（开发红线）

开发期间不得为以下需求增加复杂度：
- 自主决定研究方向或自动修改评价指标/方法定义。
- 复杂多 Agent 自由协商框架（v1 允许同一个 Coding Agent 在不同 Prompt 与权限下扮演不同角色）。
- 分布式 GPU 集群调度、Redis/Kafka/K8s 或中心数据库。
- 自研 Web 前端或复杂 TUI。
- 绕过人工审批自动发布到 OpenReview。

---

## 2. 双环架构与六层逻辑视图

系统由 **外环（Review & Response Loop）** 与 **内环（Experiment & Evidence Loop）** 组成，通过 `Task` 和 `Evidence` 两个契约实体衔接：

```text
+-------------------------------------------------------------------+
|  L6: HITL Approval Gate & Isolated Publisher  (独立权限边界)        |
+-------------------------------------------------------------------+
|  Interface Layer: Python CLI (Typer)  -->  [Future: MCP Adapter]  |
+-------------------------------------------------------------------+
|  Orchestration / Controller Layer (唯一状态写入者、锁、预算、事件)    |
+-------------------------------+-----------------------------------+
|  Outer Loop (L1, L2, L5)      |  Inner Loop (L3, L4)              |
|  - L1 Review Ingestion        |  - L3 Task Spec & Protocol Lock   |
|  - L2 Triage & Planning       |  - L3 Worktree & Local GPU Sched  |
|  - L5 Paper Rev / Synthesis   |  - L3 Experiment Runner           |
|  - L5 Deterministic Linters   |  - L4 Evidence Validator & Store  |
+-------------------------------+-----------------------------------+
|  Storage & State Kernel (File-First: events.jsonl / JSON / YAML)  |
+-------------------------------------------------------------------+
|  Domain Models & Schemas (Pydantic v2: Issue/Task/Run/Evidence..) |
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
├── src/
│   └── rebuttalflow/
│       ├── __init__.py
│       ├── models/                 # [Layer 0] 纯 Pydantic v2 数据模型与枚举（无 IO）
│       │   ├── config.py
│       │   ├── events.py
│       │   ├── review.py
│       │   ├── issue.py
│       │   ├── task.py
│       │   ├── run.py
│       │   ├── evidence.py
│       │   ├── claim.py
│       │   ├── response.py
│       │   └── approval.py
│       ├── state/                  # [Layer 1] File-First 存储、锁、原子写入、状态机、事件重放
│       │   ├── workspace.py        # .rebuttal/ 目录布局解析与初始化
│       │   ├── locking.py          # filelock 封装与超时策略
│       │   ├── atomic_io.py        # 临时文件 + fsync + os.replace 原子读写
│       │   ├── event_log.py        # events.jsonl 只追加读写与校验
│       │   ├── machines.py         # 各实体状态机定义与转移守卫
│       │   └── snapshot.py         # state/*.json 快照读写与从事件日志重建
│       ├── controller/             # [Layer 2] 核心业务控制器（唯一状态写入口）
│       │   ├── project.py          # init / status / config validate
│       │   ├── issue_ctrl.py       # Issue 创建、流转、关联与人工确认
│       │   ├── task_ctrl.py        # Task 创建、Protocol Hash/Lock、审批状态
│       │   ├── run_ctrl.py         # Run 生命周期登记与 Manifest 写入
│       │   ├── evidence_ctrl.py    # Evidence 登记、验证流转与 Claim 映射
│       │   └── approval_ctrl.py    # 审批单生成、Hash 绑定与失效校验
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
│       │   ├── verifier.py         # 审批单、Hash、字数、目标 Forum 预检
│       │   └── openreview_pub.py   # 仅在独立凭证环境下执行的写入客户端
│       ├── cli/                    # [Layer 4] Typer CLI 入口（薄壳，不含业务逻辑）
│       │   ├── main.py
│       │   ├── review_cmd.py
│       │   ├── issue_cmd.py
│       │   ├── task_cmd.py
│       │   ├── evidence_cmd.py
│       │   ├── draft_cmd.py
│       │   └── publish_cmd.py
│       └── mcp/                    # [Layer 4 - Phase 4+ 预留] MCP 只读/受控工具适配层
│           └── __init__.py
└── tests/
    ├── unit/                       # 按子包镜像的单元测试
    ├── integration/                # Mock OpenReview / Toy Experiment / LaTeX 集成测试
    ├── fault_injection/            # 崩溃、并发锁、断电、篡改协议、过期审批测试
    └── fixtures/                   # 脱敏审稿样本、Toy 实验脚本、Mock LaTeX 项目
```

---

## 5. 模块依赖分层红线（Architecture DAG）

为保证系统可测试、可演进，所有 Python import 必须严格服从单向依赖（可在 CI 中通过静态检查强制执行）：

```text
Layer 4 (cli, mcp)
   │
   ▼
Layer 3 (outer_loop, inner_loop, publisher)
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
4. `outer_loop/` 与 `inner_loop/` 彼此之间 **禁止直接相互导入**，二者只能通过 `controller/` 和 `models/` 交互。
5. `publisher/` **禁止** 被 `outer_loop/` 或 `inner_loop/` 导入；CLI 的 `submit` 命令仅作为独立入口调用 `publisher/`。
6. `cli/` 与未来的 `mcp/` 只能做参数解析、调用 `controller/` 或服务层、格式化输出（支持 `--json` 与 `--dry-run`），**禁止**在 CLI 层编写业务判断或直接写文件。

---

## 6. 面向 Phase 5 & 6 的扩展预留

虽然 v1 只交付本地 Rebuttal 工具，但架构上必须提前保留以下低成本抽象点，避免未来推倒重来：

1. **Claim 一等实体**：在 `models/claim.py` 和 `.rebuttal/claims/` 中预留轻量结构，支撑 Phase 5 从「审稿驱动」演进为「Claim 驱动」。
2. **Execution Backend 抽象接口**：`inner_loop/scheduler/` 与 `runner/` 通过 `Protocol`（Python `typing.Protocol`）定义调度与执行接口，v1 仅提供 `LocalGPUBackend`，未来可扩展 Slurm / 云端集群。
3. **Review Source 抽象接口**：`outer_loop/ingestion/` 通过 `ReviewSource` 协议隔离 OpenReview API，未来可接入本地 Markdown/PDF 导入或其他投稿平台。
4. **Workflow Plugin 边界**：`rebuttalflow` 核心内核（`models` + `state` + `controller` + `inner_loop`）与 Rebuttal 专属逻辑（`outer_loop` + `publisher`）物理分包，为 Phase 6 抽象为通用 Research Harness 奠定基础。
