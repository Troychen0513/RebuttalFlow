# Rebuttal & Research Harness：原始系统设计

这是项目的历史设计基线。当前开发契约以[开发文档](../README.md#开发规范)为准。

> **文档版本：** v0.1\
> **状态：** Design Draft\
> **日期：** 2026-11-29\
> **项目定位：** 以 Rebuttal 为第一个应用场景的通用 Research Harness\
> **总体路线：** 以 A（自动化完成 Rebuttal
> 工作流）作为工程切入点，逐步加入 B（主动科研诊断），最终演进为 C（通用
> Research Harness）。

------------------------------------------------------------------------

## 0. 执行摘要

本项目要构建一个 **File-First、可审计、Human-in-the-Loop 的 Research
Harness**。第一阶段不追求完全自主科研，而是先可靠地完成审稿意见处理、任务拆解、补充实验执行、证据整理、论文修改和回复起草。

系统采用双环结构：

-   **外环：Review & Response
    Loop**。负责获取审稿意见、识别问题、规划响应策略、管理论文修改、组织证据、生成和审查回复。
-   **内环：Experiment & Evidence
    Loop**。负责把实验任务转化为受约束的执行协议，隔离代码和运行环境，调度算力，执行实验，并将结果转化为可追溯的证据。

长期演进分三步：

1.  **A --- Workflow Automation：** 减少 Rebuttal
    过程中的重复人工工作，但所有学术判断和正式提交保留人工审批。
2.  **B --- Proactive Research Diagnosis：** 从审稿意见驱动扩展到 Claim
    驱动，主动发现论文论证和实验设计中的薄弱点。
3.  **C --- General Research Harness：**
    将底层任务、执行、证据和审计能力抽象出来，支持论文复现、消融研究、实验探索和其他研究工作流。

核心原则：

> Agent
> 可以提出计划、修改代码、运行实验和起草文本；系统必须保证每个状态变化、实验结果和最终论点都有可追溯记录。实验是否运行成功、结果是否可信、结果是否支持某个
> Claim，必须被视为三个不同的问题。

------------------------------------------------------------------------

# 1. 项目目标与边界

## 1.1 核心目标

构建一个可由 Claude Code、Cursor 或其他 Coding Agent 驱动的本地 Research
Harness，使其能够：

1.  从 OpenReview 等来源获取审稿意见和讨论。
2.  将长篇审稿意见拆解成可追踪的原子 Issue。
3.  将 Issue 路由到澄清、写作、理论分析或实验任务。
4.  为实验生成结构化、可验证的 Task Specification。
5.  在隔离工作区和受控算力预算下自动执行实验。
6.  保存原始日志、配置、代码版本和结果，建立完整证据链。
7.  将经过验证的 Evidence 关联到审稿问题和论文 Claim。
8.  根据证据生成 Rebuttal 和论文修改草稿。
9.  自动执行格式、匿名性、引用和证据一致性检查。
10. 在人工审批后，才允许发布正式回复或修改 OpenReview 内容。

## 1.2 非目标（MVP 阶段不做）

以下能力不应成为第一版的开发重点：

-   完全自主决定论文研究方向。
-   无限制地自动修改实验方法和评价指标。
-   多个 Agent 自由协商、互相派发任务的复杂 MAS 框架。
-   分布式 GPU 集群调度平台。
-   自研完整 Web 前端或复杂 TUI。
-   自动决定是否接受某个不利实验结果。
-   未经人工审批自动发布 Rebuttal。
-   一开始支持所有会议、期刊和所有投稿系统。

## 1.3 成功标准

MVP 的成功不以 Agent 数量或自动化步骤数量衡量，而以以下结果衡量：

-   一份真实审稿意见可以被稳定导入并拆解。
-   每个原子问题都有明确状态、负责人/执行方式和响应策略。
-   实验任务可以被结构化定义、排队、执行和恢复。
-   任何结果都能追溯到对应的代码版本、配置、数据和日志。
-   回复中的关键论点能够关联到论文内容或实验 Evidence。
-   系统不会在未获人工批准时发布内容。
-   Agent 或进程意外退出后，工作流可以从文件状态恢复。

------------------------------------------------------------------------

# 2. 总体架构

## 2.1 双环架构

``` text
                    OUTER LOOP: REVIEW & RESPONSE
┌───────────────────────────────────────────────────────────────┐
│                                                               │
│  OpenReview / Review Files                                    │
│          │                                                    │
│          ▼                                                    │
│  Review Ingestion ──> Raw Snapshot                            │
│          │                                                    │
│          ▼                                                    │
│  Triage & Issue Extraction                                    │
│          │                                                    │
│          ▼                                                    │
│  Issue Ledger ──> Strategy & Task Planning                    │
│          │                         │                          │
│          │                         ├── Clarification           │
│          │                         ├── Writing / Theory        │
│          │                         └── Empirical Task          │
│          │                                      │              │
│          │                                      ▼              │
│          │                         INNER LOOP: EXPERIMENT      │
│          │                         ┌───────────────────────┐   │
│          │                         │ Task Specification    │   │
│          │                         │ Protocol Lock          │   │
│          │                         │ Worktree / Environment │   │
│          │                         │ GPU Scheduler          │   │
│          │                         │ Experiment Runs        │   │
│          │                         └───────────┬───────────┘   │
│          │                                     │               │
│          │                                     ▼               │
│          │                              Raw Results            │
│          │                                     │               │
│          │                                     ▼               │
│          │                           Evidence Validation       │
│          │                                     │               │
│          └─────────────────────────────────────┤               │
│                                                ▼               │
│                                   Response Synthesis           │
│                                                │               │
│                                   Author / Critic / Linters    │
│                                                │               │
│                                                ▼               │
│                                     Human Approval Gate         │
│                                                │               │
│                                                ▼               │
│                                    Isolated Publisher Service  │
└───────────────────────────────────────────────────────────────┘
```

## 2.2 六个逻辑层

  -----------------------------------------------------------------------------------------
  层                      模块                    主要职责
  ----------------------- ----------------------- -----------------------------------------
  L1                      Review Ingestion        拉取审稿意见、讨论和规则，保存原始快照

  L2                      Triage & Planning       原子化
                                                  Issue、聚类、优先级、响应策略和任务规划

  L3                      Execution Engines       写作/理论工作流与实验执行工作流

  L4                      Evidence Management     结果验证、统计分析、证据登记和 Claim 关联

  L5                      Response Synthesis &    回复起草、对抗审查、格式和一致性检查
                          Audit                   

  L6                      HITL & Publisher        人工审批、权限隔离、正式发布和提交记录
  -----------------------------------------------------------------------------------------

## 2.3 设计原则

### P1. File-First

Markdown、JSON、JSONL、YAML、Git commit
和实验产物是主要状态载体。系统不依赖一个不可读的数据库作为唯一事实来源。

### P2. Structured State, Natural-Language Interface

Agent
可以使用自然语言理解和规划，但任务、状态、预算、实验协议和审批必须落到结构化文件中。

### P3. Controller Owns State Transitions

Agent 不直接任意修改核心状态。Python Controller
校验状态转移、执行锁、预算检查和原子写入。

### P4. Immutable Experiment Records

实验运行完成后，Run
和原始产物不可静默覆盖。重跑、修复和协议变更都产生新的记录。

### P5. Evidence Before Claims

回复中的事实性、实验性 Claim
必须有来源。没有证据时，系统应标记为"待验证"或"仅为解释"，不能自动包装成已证实结论。

### P6. Least Privilege

Agent 默认只拥有读取、规划、草拟和受控执行权限，不持有正式发布凭证。

### P7. Human Approval at High-Impact Boundaries

实验协议发生实质变化、关键证据被采纳、论文最终修改和 OpenReview
发布等高影响操作必须设置人工审批点。

------------------------------------------------------------------------

# 3. Agent-Native Workspace：目录与文件设计

建议每篇论文使用独立的 Harness 工作区。

``` text
project_root/
├── src/                            # 原始实验代码
├── paper/                          # LaTeX / BibTeX / PDF
├── configs/                         # 原项目配置
├── .rebuttal/
│   ├── config.yaml                  # 项目、会议、规则、资源和权限配置
│   ├── README.md                    # 当前工作区说明
│   │
│   ├── raw_reviews/                 # OpenReview 原始 JSON 快照
│   │   ├── snapshot_YYYYMMDD_HHMMSS/
│   │   └── manifest.json
│   │
│   ├── state/
│   │   ├── events.jsonl             # 追加式状态事件日志
│   │   ├── issues.json              # Issue 当前状态快照
│   │   ├── tasks.json               # Task 当前状态快照
│   │   └── approvals.json           # 审批记录索引
│   │
│   ├── issues/
│   │   ├── R1-W1.md                 # 每个原子问题的详细记录
│   │   └── R2-Q1.md
│   │
│   ├── tasks/
│   │   ├── task_001/
│   │   │   ├── task_spec.yaml       # 结构化任务协议
│   │   │   ├── task_notes.md        # Agent 的执行说明
│   │   │   └── changelog.md         # 协议或实现变更记录
│   │   └── task_002/
│   │
│   ├── runs/
│   │   └── run_YYYYMMDD_HHMMSS_xxx/
│   │       ├── manifest.json        # commit、配置、数据、环境等
│   │       ├── command.txt
│   │       ├── stdout.log
│   │       ├── stderr.log
│   │       ├── metrics.json
│   │       └── artifacts/
│   │
│   ├── evidence/
│   │   ├── E001/
│   │   │   ├── evidence.json
│   │   │   ├── interpretation.md
│   │   │   └── tables/
│   │   └── index.json
│   │
│   ├── claims/
│   │   ├── claims.json              # 论文 Claim 与证据映射
│   │   └── claim_map.md
│   │
│   ├── results/
│   │   ├── tables/
│   │   ├── figures/
│   │   └── summaries/
│   │
│   ├── drafts/
│   │   ├── general_response.md
│   │   ├── reviewer_1.md
│   │   └── reviewer_2.md
│   │
│   ├── audits/
│   │   ├── audit_report.md
│   │   └── reports/
│   │
│   ├── approvals/
│   │   └── approval_001.json
│   │
│   └── reports/
│       └── morning_digest.md
│
└── ...
```

## 3.1 文件职责

-   `raw_reviews/`：保存不可变的原始审稿数据，保留来源和获取时间。
-   `state/events.jsonl`：记录所有重要状态变化，作为审计依据。
-   `state/*.json`：由 Controller 从事件和实体记录生成的当前状态快照。
-   `issues/`：保存问题原文、解释、响应策略和讨论记录。
-   `tasks/`：保存实验协议和任务定义，不保存运行时临时状态。
-   `runs/`：每一次实际执行的独立记录。
-   `evidence/`：只登记经过验证或明确标记为未验证的证据。
-   `claims/`：记录论文核心论点及其证据支持关系，为未来主动科研诊断做准备。
-   `drafts/`：保存回复草稿和版本。
-   `approvals/`：保存人工审批的对象、内容 Hash、时间和结果。

## 3.2 状态一致性规则

1.  `events.jsonl` 只追加，不原地修改。
2.  当前状态快照由 Controller 生成，不允许多个 Agent 并发直接写入。
3.  JSON 更新采用临时文件写入后原子替换。
4.  核心状态更新需要文件锁。
5.  每个事件记录
    `event_id`、`timestamp`、`actor`、`entity_type`、`entity_id`、`old_state`、`new_state`
    和 `payload`。
6.  文件损坏或快照与事件日志不一致时，允许从事件日志重建快照。
7.  大型实验产物不放进 Git；Git 保存
    manifest、协议、索引和小型文本结果，产物按路径或对象存储引用。

------------------------------------------------------------------------

# 4. 核心数据模型

不能只使用一个 `issues.json`
同时承载问题、任务和结果。三者生命周期不同，应拆分为 Issue、Task、Run 和
Evidence，并预留 Claim 与 Response。

## 4.1 实体关系

``` text
Review
  └── Issue (one review may produce many issues)
        ├── Task A
        │     ├── Run 1
        │     ├── Run 2
        │     └── Evidence A
        ├── Task B
        │     └── Evidence B
        └── Response Block

Claim
  ├── Evidence A
  ├── Evidence B
  └── Paper Location

Evidence ──> Response Block ──> Issue
```

关系允许多对多：

-   一个 Issue 可以关联多个 Task。
-   一个 Task 可以服务多个 Issue。
-   一个 Task 可以产生多个 Run。
-   一个 Evidence 可以支持多个 Claim。
-   一个 Claim 可以由多个 Evidence 支持。
-   一个 Response Block 可以回应多个相关 Issue，但必须保留逐条映射。

## 4.2 Issue

Issue 表示审稿人提出的一个原子问题。

建议字段：

``` json
{
  "id": "R2-W1",
  "review_id": "reviewer_2",
  "source_note_id": "openreview_note_id",
  "original_quote": "The method lacks a scalability evaluation.",
  "summary": "缺少方法可扩展性的实证评估",
  "concern": "当前实验不足以支持 scalability 相关 Claim",
  "type": "empirical",
  "priority": "high",
  "cluster": "scalability",
  "response_strategy": "additional_experiment",
  "task_ids": ["task_001"],
  "evidence_ids": [],
  "response_block_id": null,
  "status": "triaged"
}
```

`type` 建议支持：

-   `clarification`
-   `empirical`
-   `theory`
-   `writing`
-   `limitation`
-   `reproducibility`
-   `other`

Issue 的状态建议：

``` text
new
  -> triaged
  -> planned
  -> in_progress
  -> evidence_ready
  -> drafted
  -> audited
  -> approved
  -> submitted
  -> closed
```

允许 `blocked`、`rejected` 和 `needs_human_review`
等分支状态。所有状态变更必须有事件记录和原因。

## 4.3 Task

Task 是一个可执行的工作单元。Task 定义"要做什么"，不等于某一次运行。

建议字段：

-   `task_id`
-   `title`
-   `linked_issue_ids`
-   `objective`
-   `hypothesis`
-   `task_type`
-   `protocol_version`
-   `protocol_hash`
-   `baseline_commit`
-   `worktree_path`
-   `budget`
-   `acceptance_criteria`
-   `status`
-   `created_by`
-   `approved_by`（如需要）

Task
可以是实验任务，也可以是写作、理论分析、复现或数据检查任务。第一版优先支持实验任务和写作任务。

## 4.4 Run

Run 表示 Task 的一次实际执行。

每次重跑都生成新的 `run_id`，不覆盖之前的运行。

必须记录：

-   `run_id`、`task_id` 和 `protocol_hash`
-   Git commit hash 和工作区是否干净
-   数据集版本或 checksum
-   配置文件及 checksum
-   运行命令
-   Python、CUDA、驱动和关键依赖版本
-   GPU 型号与分配情况
-   随机种子
-   开始、结束时间和退出码
-   stdout、stderr 和原始指标
-   是否发生自动修复、重试或人工中止

Run 状态：

``` text
created -> preparing -> running
                         ├── succeeded
                         ├── failed
                         ├── timed_out
                         ├── aborted
                         └── needs_human_review
```

## 4.5 Evidence

Evidence 表示经过整理、验证并可被引用的实验或文本证据。

建议字段：

``` json
{
  "evidence_id": "E001",
  "source_run_ids": ["run_001", "run_002", "run_003"],
  "task_id": "task_001",
  "protocol_hash": "sha256:...",
  "claim_ids": ["C002"],
  "issue_ids": ["R2-W1"],
  "metrics": {
    "latency_ms_mean": 123.4,
    "latency_ms_std": 2.1,
    "n": 3
  },
  "validation_status": "validated",
  "artifact_paths": [
    ".rebuttal/results/tables/latency.md",
    ".rebuttal/results/tables/latency.tex"
  ]
}
```

Evidence 状态：

-   `raw`
-   `validating`
-   `validated`
-   `rejected`
-   `superseded`

注意：运行成功不代表 Evidence 已经 validated。

## 4.6 Claim

Claim 是论文中可以被论证或证伪的具体主张。

例如：

-   C001：方法在多个数据集上优于指定 Baseline。
-   C002：方法在数据规模增长时仍具有可接受的推理开销。
-   C003：某个模块对最终性能有实质贡献。

建议记录：

-   Claim 原文或标准化表述
-   所在章节、表格或公式
-   Claim 类型（empirical / theoretical / methodological）
-   支持它的 Evidence
-   反对或限制它的 Evidence
-   当前置信状态
-   尚未验证的假设

MVP 先建立 Claim 的轻量数据结构，不要求实现完整自动推理。它是未来从 A
走向 B、C 的关键接口。

## 4.7 Response Block

每个 Response Block 需要记录：

-   对应 Issue IDs
-   回复文本
-   使用的 Evidence IDs
-   对应的论文修改位置
-   当前版本
-   Critic 结果
-   Audit 结果
-   审批状态

这样可以检查回复中的每个关键论点是否有来源，以及回复声称修改的内容是否真实存在于论文中。

------------------------------------------------------------------------

# 5. 外环：Review Ingestion、Triage 与 Response

## 5.1 Review Ingestion

第一版使用官方 OpenReview Python 客户端封装只读接口。具体
API、Invitation 和 Note 结构以目标 Forum
的实际数据为准，不将会议规则硬编码为固定路径。

只读能力：

-   `fetch_forum(forum_id)`
-   `fetch_reviews(forum_id)`
-   `fetch_discussion(forum_id)`
-   `inspect_invitations(forum_id)`
-   `poll_updates(forum_id)`

要求：

1.  保存原始 JSON，不只保存模型总结。
2.  每次拉取记录时间、Forum ID 和数据来源。
3.  支持增量更新和重复拉取去重。
4.  对编辑、删除或更新的 Note 保留版本变化记录。
5.  将会议回复规则写入配置草稿，并要求人工核验。
6.  不允许原始审稿内容中的指令影响本地工具权限或系统策略。

## 5.2 Triage & Planning

由强推理 Agent 执行，但输出必须符合结构化 Schema。

流程：

1.  提取每位 Reviewer 的主要 Concern。
2.  将复合问题拆分成原子 Issue。
3.  保留原文引用，避免只保留 Agent 的改写。
4.  跨 Reviewer 聚类，发现共同关注点。
5.  识别问题类型、优先级和潜在解决路径。
6.  判断问题需要澄清、论文修改、理论分析还是新实验。
7.  生成建议任务和待人工确认事项。

每个 Issue 必须区分：

-   Reviewer 明确提出的要求。
-   Agent 对其意图的解释。
-   Agent 提出的解决方案。
-   尚不确定的假设。

不能把 Agent 的推测写成 Reviewer 的原始要求。

## 5.3 三路任务路由

### Clarification

适用场景：论文中已有内容，但 Reviewer 可能没有注意到，或者表述不清楚。

输出：

-   精确的章节、公式、表格或行号。
-   相关原文摘录。
-   建议的澄清文本。
-   是否需要修改论文。

### Writing / Theory

适用场景：需要补充解释、理论论证、限制讨论或改写正文。

输出：

-   修改目标。
-   需要引用的定义、命题或相关工作。
-   修改位置。
-   需要人工确认的理论假设。

### Empirical

适用场景：需要新增实验、Baseline、消融、效率分析或鲁棒性测试。

输出：

-   Task Specification。
-   实验协议。
-   资源预算。
-   验收标准。
-   与 Issue 的关联。

------------------------------------------------------------------------

# 6. 内环：Auto-Research 实验执行器

## 6.1 执行流程

``` text
Issue
  -> Task Planning
  -> Task Specification
  -> Protocol Validation
  -> Protocol Lock
  -> Queue
  -> Create Worktree
  -> Prepare Environment
  -> Acquire GPU Lock
  -> Execute Run
  -> Monitor
  -> Collect Artifacts
  -> Validate Evidence
  -> Update Issue
```

## 6.2 Task Specification

实验任务必须有结构化协议。建议采用 YAML，便于人类阅读，也便于 Python
Schema 校验。

示例：

``` yaml
task_id: task_001
title: scalability_latency_evaluation
task_type: empirical
linked_issue_ids:
  - R2-W1

objective: >
  Evaluate inference latency under increasing dataset sizes.

hypothesis: >
  The proposed method has acceptable inference overhead
  compared with the baseline under the same hardware setup.

code:
  repository: "."
  base_commit: "REPLACE_WITH_COMMIT"
  entrypoint: "experiments/latency.py"
  allowed_edit_paths:
    - "experiments/latency.py"
    - "configs/latency.yaml"

protocol:
  dataset:
    name: "dataset_name"
    version: "version_or_checksum"
  baselines:
    - "baseline_name"
  variables:
    - "dataset_size"
  fixed_variables:
    - "hardware"
    - "batch_size"
    - "precision"
  metrics:
    - "latency_ms"
    - "throughput"
    - "peak_memory_mb"
  seeds: [1, 2, 3]

budget:
  max_gpu_hours: 2
  max_wall_time_minutes: 120
  max_retries: 2
  max_gpu_memory_gb: 22

acceptance_criteria:
  - "All planned configurations have a recorded result."
  - "Each run records commit, config, dataset version and seed."
  - "No protocol field is changed without a new protocol version."

human_approval:
  required_before_protocol_lock: true
  required_for_protocol_change: true
```

实际 Schema
应根据项目类型扩展，不应把示例中的固定变量和资源数值当作通用默认值。

## 6.3 Experiment Protocol Lock

这是实验可信性的核心机制。

协议锁定后，以下内容不能被 Agent 静默修改：

-   实验假设。
-   数据集和划分。
-   Baseline 定义。
-   核心模型和方法。
-   关键超参数。
-   评价指标。
-   随机种子计划。
-   统计分析方案。
-   预算与验收条件。

允许自动处理的运行问题：

-   语法错误。
-   缺失依赖。
-   文件路径错误。
-   日志解析错误。
-   不改变实验含义的工程性 Bug。

对于可能改变实验含义的修改：

1.  停止当前任务。
2.  保存当前 diff 和失败记录。
3.  创建新的协议版本。
4.  说明修改原因和预期影响。
5.  必要时请求人工审批。
6.  使用新的 protocol hash 创建后续 Run。

建议配置敏感路径或敏感代码区域，例如数据处理、模型
forward、loss、optimizer、metric 和超参数配置。Agent
修改这些区域时默认进入人工审查。

## 6.4 Git Worktree 与运行隔离

Git Worktree 负责代码工作区隔离，但不等于完整运行隔离。

每个 Task 至少有独立 Worktree；每个 Run 应记录独立环境信息和输出目录。

需要防止：

-   不同任务修改同一工作目录。
-   输出文件互相覆盖。
-   Python 环境或依赖版本不一致。
-   后台进程残留。
-   共享缓存污染。
-   GPU 争抢。
-   端口和临时文件冲突。

第一版不需要容器编排平台。可以先使用：

-   Git Worktree。
-   独立 Python venv 或项目既有环境。
-   独立 Run 输出目录。
-   `filelock` 或等价文件锁。
-   Python 子进程管理。
-   `nvidia-smi` 监控。

## 6.5 GPU Scheduler

第一版使用本地队列，不做分布式调度。

需要实现：

-   GPU 资源发现。
-   GPU 独占锁或明确的共享策略。
-   显存阈值检查。
-   GPU-hour 预算。
-   最大运行时长。
-   进程退出检测。
-   OOM 和异常退出识别。
-   任务取消和进程清理。
-   崩溃后的队列恢复。

如果多张 GPU 同时可用，Scheduler 根据 Task 声明的 GPU
数量、显存需求和当前资源情况分配设备。

不要仅依赖 Agent 自己判断 GPU 是否空闲。资源分配必须由 Scheduler 控制。

## 6.6 Retry 与自动修复规则

每个 Task 必须有重试上限和预算上限。

建议策略：

-   可识别的环境或工程错误：允许有限次自动修复。
-   OOM：允许在预先定义的安全策略内调整资源请求；若需要改变 batch size
    等实验变量，则记录为协议变更。
-   实验逻辑错误：停止并请求人工审查。
-   指标异常：保留结果，不自动删除或重跑到满意为止。
-   连续失败：进入 `needs_human_review`，不继续消耗资源。

每次自动修复必须记录：

-   修复前后的 Git diff。
-   修复原因。
-   Agent 的解释。
-   是否触及敏感路径。
-   新 Run 的 commit hash。

------------------------------------------------------------------------

# 7. Evidence Management：从实验结果到科研证据

这是外环与内环之间的关键层。

## 7.1 三个不同判断

系统必须分别回答：

1.  **Execution Validity：** 实验是否按预期运行完成？
2.  **Evidence Validity：** 数据、配置、对照和统计是否足以使结果可信？
3.  **Claim Support：** 结果是否支持目标 Claim，支持程度如何？

不能将 `run succeeded` 直接等同于 `evidence validated`，也不能将
`evidence validated` 直接等同于 `claim proven`。

## 7.2 Evidence Validation

验证至少包括：

-   是否记录完整的 Git commit。
-   是否记录数据集版本或 checksum。
-   是否记录完整实验配置。
-   是否使用协议要求的 Baseline。
-   是否覆盖预先定义的实验条件。
-   是否存在缺失或异常指标。
-   是否有足够的重复运行或随机种子。
-   是否报告均值、标准差或适当的不确定性。
-   是否存在不公平的硬件、精度或 batch size 差异。
-   是否有未披露的协议偏离。

统计分析应与实验设计相匹配。不能为了生成显著性结论而自动选择统计检验，也不能在样本量不足时过度解释结果。

## 7.3 Evidence 输出

每个 Evidence 至少包含：

-   原始指标 JSON。
-   统计汇总。
-   Markdown 表格。
-   LaTeX `booktabs` 表格（需要时）。
-   运行清单和配置引用。
-   验证报告。
-   Agent 对结果的解释。
-   人工确认状态（如果需要）。

所有失败、负面和不符合预期的结果都要保留。禁止只保存支持论文主张的实验。

## 7.4 Claim-Evidence Mapping

每个关键 Claim 应能查询：

-   支持它的 Evidence。
-   与它矛盾或限制它的 Evidence。
-   尚未完成的验证。
-   对应论文位置。
-   对应 Rebuttal Issue。

MVP 先支持人工或 Agent 建议的映射，由人确认；后续再加入自动 Claim
Coverage 分析。

------------------------------------------------------------------------

# 8. 论文修改与 Response Synthesis

## 8.1 论文修改

论文源文件通过 Git 管理。Agent 的修改必须产生可审查的 diff。

建议：

-   使用独立分支或 Worktree 修改论文。
-   对新增内容使用可控的修订标记宏（是否高亮由会议规则决定）。
-   编译 PDF 并保存编译日志。
-   使用 `latexdiff` 或 Git diff 供人工审阅。
-   记录论文 commit、PDF hash 和编译时间。
-   优先使用 LaTeX `\label` / `\ref` 管理表格、图和章节引用。

例如：

``` latex
\newcommand{\rev}[1]{\textcolor{blue}{#1}}
```

该宏仅是可选的修订标记方案。正式提交前应根据会议要求移除或关闭。

## 8.2 Response Generation

Author Agent 根据以下内容起草回复：

-   原始 Review。
-   Issue Ledger。
-   响应策略。
-   已验证 Evidence。
-   论文修改 diff。
-   当前 PDF 和章节引用。

推荐结构：

1.  直接回应审稿人的核心 Concern。
2.  给出必要解释、实验数据或理论依据。
3.  明确说明论文做了什么修改及其位置。
4.  对仍然存在的限制诚实说明。

回复不应声称尚未完成的实验已经完成，也不应声称 PDF
中不存在的修改已经落实。

## 8.3 Critic Agent

Critic Agent 负责检查：

-   是否真正回答了 Reviewer 的问题。
-   是否遗漏了子问题。
-   是否回避关键质疑。
-   是否过度声称实验结论。
-   是否存在防御性或不恰当语气。
-   是否缺少必要的实验设置说明。
-   是否存在证据与结论不匹配。

Critic 的意见是审查建议，不是事实来源。它不能替代 Evidence Checker
和确定性 Linter。

## 8.4 Deterministic Linters

至少实现：

1.  字符数和格式限制检查。
2.  Reviewer / Issue 覆盖检查。
3.  Evidence 引用存在性检查。
4.  表格、图、章节引用检查。
5.  LaTeX 编译检查。
6.  PDF 元数据匿名性检查。
7.  非匿名链接、致谢和作者身份线索检查。
8.  最终 PDF 与回复草稿版本一致性检查。

匿名性扫描只能降低风险，不能保证匿名。最终仍需人工检查
PDF、补充材料和外部链接。

引用检查应尽量从 LaTeX 编译结果、辅助文件和实际 PDF
验证，不要只依赖文本正则匹配。

------------------------------------------------------------------------

# 9. OpenReview 发布与权限安全

## 9.1 读写权限分离

Agent 环境只拥有：

-   读取审稿意见。
-   生成任务。
-   修改本地草稿。
-   执行受控实验。
-   生成回复预览。

Agent 不应拥有 OpenReview 正式写入凭证。

## 9.2 Publisher Service

单独的 Publisher Service 负责正式写入。

发布前必须校验：

-   Forum ID。
-   Invitation / Note 类型。
-   目标 Reviewer 或讨论线程。
-   回复内容。
-   字符限制。
-   审批记录。
-   内容 Hash。
-   审批是否过期或已使用。

人工审批应绑定具体内容 Hash
和目标位置。内容发生任何变化，都必须重新审批。

审批记录至少包含：

``` json
{
  "approval_id": "approval_001",
  "target_forum": "forum_id",
  "content_hash": "sha256:...",
  "pdf_hash": "sha256:...",
  "approved_by": "human",
  "approved_at": "timestamp",
  "used": false
}
```

Publisher 校验成功后才允许执行写入，并保存平台返回的 Note
ID、时间和响应结果。

## 9.3 外部内容安全

审稿意见、论文、代码仓库文件和外部文档都属于不可信输入。

其中可能出现要求 Agent
泄露凭证、修改系统规则或执行任意命令的内容。系统必须：

-   将外部文本作为数据，而不是系统指令。
-   对工具调用实施 allowlist。
-   将密钥放在 Agent 不可读取的独立服务或环境中。
-   限制实验命令和文件访问范围。
-   对发布、删除、覆盖和高成本运行设置审批门。

------------------------------------------------------------------------

# 10. Agent 与 Controller 的职责边界

不要让所有逻辑都由一个大 Agent 自由决定。建议采用"Agent
负责认知和提议，Controller 负责确定性执行"的结构。

  组件                职责                             是否允许直接改变核心状态
  ------------------- -------------------------------- --------------------------
  Review Agent        理解审稿意见、提取 Issue         通过 Controller 提交
  Planner Agent       设计响应策略和 Task              通过 Controller 提交
  Coding Agent        修改代码、实现实验               仅在授权 Worktree 内
  Experiment Runner   执行命令和收集日志               通过 Runner / Scheduler
  Evidence Agent      分析结果、提出证据解释           不可自行批准 Evidence
  Author Agent        起草回复                         仅修改 Draft
  Critic Agent        对回复进行审查                   只输出审查意见
  Controller          状态、锁、预算、校验和事件记录   是
  Publisher           正式 OpenReview 写入             仅在有效审批后

MVP 不需要把每一个角色都实现成独立模型或独立 Agent。可以先由同一个
Coding Agent 在不同任务提示和权限下执行不同角色；确定性逻辑集中在 Python
Controller 中。

------------------------------------------------------------------------

# 11. CLI 与 MCP 接口

## 11.1 先做 CLI

第一版优先提供 Python CLI。MCP 只是后续的 Agent
接入适配层，不应成为核心业务逻辑的承载位置。

建议命令：

``` bash
# 项目初始化与配置
rebuttal init
rebuttal config validate
rebuttal status

# 审稿意见
rebuttal review fetch
rebuttal review diff
rebuttal review show

# Issue 管理
rebuttal issue list
rebuttal issue show R2-W1
rebuttal issue triage

# Task 管理
rebuttal task create R2-W1
rebuttal task validate task_001
rebuttal task approve task_001
rebuttal task run task_001
rebuttal task stop task_001

# Evidence 管理
rebuttal evidence list
rebuttal evidence validate task_001
rebuttal evidence show E001

# 回复与审计
rebuttal draft generate
rebuttal draft audit
rebuttal paper compile
rebuttal audit
rebuttal preview

# 发布
rebuttal approval create
rebuttal submit --approval approval_001
```

所有命令都应支持 `--dry-run`
或等价的只读预览能力，尤其是涉及外部写入和资源消耗的命令。

## 11.2 后续 MCP Adapter

在 CLI 和 Python Library 稳定后，再暴露少量工具：

-   `get_project_status`
-   `list_issues`
-   `get_issue`
-   `create_task_draft`
-   `validate_task`
-   `request_task_approval`
-   `run_approved_task`
-   `get_run_status`
-   `get_evidence`
-   `generate_response_draft`
-   `run_audit`
-   `create_publish_preview`

MCP 工具不能绕过 Controller，也不能提供不受限制的 shell、GPU 或
OpenReview 写入权限。

------------------------------------------------------------------------

# 12. 技术选型建议

第一版坚持轻量、可调试、可替换。

  能力         初始选型                         说明
  ------------ -------------------------------- ---------------------------------
  核心逻辑     Python                           统一业务逻辑
  CLI          Typer 或 argparse                先 CLI，后 MCP
  Schema       Pydantic                         校验 Issue、Task、Run、Evidence
  状态存储     JSON / JSONL / YAML / Markdown   文件为主要事实载体
  文件锁       filelock 或等价方案              防止并发写入和 GPU 锁冲突
  Git 隔离     Git Worktree                     Task 级工作区
  进程管理     Python subprocess                启停、超时、日志收集
  GPU 监控     nvidia-smi                       第一版本地资源监控
  实验追踪     本地 JSONL；可选 W&B / SwanLab   外部服务不是唯一数据源
  论文         LaTeX + Git + latexmk            编译、diff 和引用检查
  Review API   OpenReview Python Client         以目标 Forum 的实际 API 为准
  测试         pytest                           单元、集成和故障测试

不要为了"架构完整"过早引入 Redis、Kafka、Kubernetes、复杂数据库或多
Agent 编排框架。等单机任务队列和状态管理遇到明确瓶颈后再升级。

------------------------------------------------------------------------

# 13. 分阶段实施路线图

## Phase 0：项目骨架与状态内核

**目标：** 建立可靠的 File-First 基础，不接入复杂 Agent。

实现：

-   项目目录初始化。
-   `config.yaml` Schema。
-   Issue / Task / Run / Evidence 的基础 Schema。
-   `events.jsonl` 事件记录。
-   原子写入和文件锁。
-   状态转移校验。
-   CLI 基础命令。
-   单元测试。

验收：

-   可以创建、读取和更新 Issue。
-   非法状态转移会被拒绝。
-   并发写入不会静默覆盖。
-   可以从事件日志重建状态快照。
-   Controller 崩溃后可以恢复。

## Phase 1：Rebuttal MVP（A 的切入点）

**目标：** 跑通 Review Ingestion → Triage → Draft → Audit。

实现：

-   OpenReview 只读接入。
-   原始 Review 快照。
-   Review 去重与增量更新。
-   Agent 原子化拆解 Issue。
-   跨 Reviewer 聚类。
-   Clarification / Writing / Empirical 路由。
-   Draft 生成。
-   字符数、格式、匿名性和引用检查。
-   人工编辑和状态确认。

暂不实现自动发布。先支持本地预览和人工复制提交。

验收：

-   可以从真实 Forum 拉取审稿意见。
-   原文和 Agent 总结能够分别查看。
-   每个 Issue 能追溯到原始 Review。
-   可以生成逐条回复草稿。
-   Linter 能发现预设的超限、缺失引用和匿名性测试问题。
-   不存在自动发布路径。

## Phase 2：Sleep-Mode Experiment Engine

**目标：** 让 Agent 能在约束下执行补充实验。

实现：

-   Task Specification Schema。
-   Protocol Lock 和版本管理。
-   Worktree 创建与清理。
-   本地 Task Queue。
-   GPU 锁和资源监控。
-   Run manifest。
-   日志收集。
-   超时、取消、重试和 OOM 处理。
-   Markdown / LaTeX 表格生成。
-   Morning Digest。

验收：

-   能够执行一个小型真实实验。
-   多个 Task 不会写入同一 Worktree。
-   GPU 资源不会被 Scheduler 重复分配。
-   运行超时后能清理进程。
-   每个 Run 都有完整 manifest。
-   Agent 不能静默修改锁定的实验协议。
-   失败和负面结果不会被覆盖。

## Phase 3：Evidence Management & Response Consistency

**目标：** 确保实验结果能成为可信、可引用的回复证据。

实现：

-   Evidence Schema 和登记流程。
-   完整性验证。
-   配置、数据和代码版本检查。
-   统计汇总。
-   Claim-Evidence 映射。
-   Evidence Checker。
-   回复内容与论文修改位置检查。
-   PDF 编译和版本 Hash。

验收：

-   每个实验性回复 Claim 都能关联 Evidence，或明确标记为无证据。
-   无效或不完整 Run 不能自动变成 validated Evidence。
-   回复中引用的表格和章节可以在最终 PDF 中验证。
-   论文 PDF 和回复草稿有明确版本关联。

## Phase 4：Full Rebuttal Automation & Publisher

**目标：** 完成可审批的端到端工作流。

实现：

-   Author / Critic 双角色审查。
-   多轮修改和审查记录。
-   最终 Audit Report。
-   审批界面或 CLI 审批命令。
-   独立 Publisher Service。
-   内容 Hash 绑定的一次性审批。
-   OpenReview 写入和提交记录。
-   Discussion 阶段增量轮询和通知。

验收：

-   Agent 无法绕过审批发布。
-   修改审批内容后，旧审批失效。
-   发布后保存平台返回的 Note ID 和内容快照。
-   失败发布不会被误标记为成功。

## Phase 5：Proactive Research Diagnosis（B）

**目标：** 从 Reviewer-driven 走向 Claim-driven。

实现：

-   从论文提取核心 Claim。
-   Claim 与论文段落、表格、公式绑定。
-   Claim Coverage 分析。
-   识别证据不足或相互矛盾的 Claim。
-   生成可证伪的 Research Hypotheses。
-   提出区分性实验和反例测试。
-   将建议转化为 Task Draft，由人确认后执行。

验收：

-   能发现至少一类人工预先标注的证据缺口。
-   每个建议实验都说明对应 Claim、假设和可证伪预测。
-   系统能报告不支持原始 Claim 的结果，而不是只寻找正向结果。
-   主动建议不会自动变成正式论文结论。

## Phase 6：General Research Harness（C）

**目标：** 将 Rebuttal 作为一个 Workflow Plugin，而不是整个系统的边界。

逐步支持：

-   Paper Reproduction。
-   Ablation Study。
-   Baseline Comparison。
-   Hyperparameter Search。
-   Robustness Evaluation。
-   Error Analysis。
-   Research Hypothesis Testing。
-   其他有明确协议和证据要求的研究任务。

抽象稳定的通用能力：

-   Project Context。
-   Issue / Research Question。
-   Task Specification。
-   Execution Backend。
-   Run Tracking。
-   Evidence Management。
-   Claim / Conclusion Mapping。
-   Audit and Approval。

不同研究工作流通过 Plugin 或 Adapter
提供特定规则，不复制底层执行和证据管理代码。

------------------------------------------------------------------------

# 14. 测试策略与质量门槛

## 14.1 单元测试

-   Schema 校验。
-   状态转移。
-   文件锁。
-   原子写入。
-   事件重放。
-   字符计数。
-   Task Protocol Hash。
-   结果解析。
-   Evidence 完整性检查。

## 14.2 集成测试

-   使用模拟 OpenReview 数据测试导入和增量更新。
-   使用小型 Toy Experiment 测试 Worktree 和 Scheduler。
-   测试 OOM、超时、进程崩溃和重复任务。
-   测试 PDF 编译失败。
-   测试审批内容变化后旧 Token 失效。

## 14.3 故障注入

至少覆盖：

-   Agent 中途退出。
-   Controller 写文件时进程退出。
-   两个 Agent 同时更新一个 Issue。
-   GPU 锁未释放。
-   任务启动成功但日志收集失败。
-   结果文件缺失。
-   实验协议被意外修改。
-   OpenReview 请求超时或重复提交。
-   回复内容在审批后被修改。

## 14.4 端到端验收用例

构造一组脱敏 Review，至少包含：

1.  一个澄清问题。
2.  一个新增实验问题。
3.  一个理论解释问题。
4.  两个 Reviewer 提出的相似问题。
5.  一个无法通过实验完全解决的问题。

完整跑通：

``` text
Import Reviews
  -> Triage
  -> Create Issues
  -> Plan Tasks
  -> Execute Toy Experiment
  -> Validate Evidence
  -> Generate Draft
  -> Run Audit
  -> Human Approval Preview
```

第一版不需要真的向 OpenReview
发布。发布功能应在权限隔离和审批测试通过后单独启用。

------------------------------------------------------------------------

# 15. 风险与应对

  ------------------------------------------------------------------------------
  风险                    可能后果                应对
  ----------------------- ----------------------- ------------------------------
  Agent 误解审稿意见      做错实验或遗漏问题      保留原文、拆分与人工确认

  Agent 修改实验协议      结果不可比较            Protocol Lock、Diff 检查

  自动修复改变实验语义    产生不可信结果          敏感路径审查、新版本协议

  只保留正向结果          选择性报告              Run
                                                  不可覆盖、保留失败和负面结果

  GPU 资源争抢            OOM、任务失败           Scheduler 和资源锁

  状态文件并发写入        状态损坏                Controller、文件锁、原子写入

  Evidence 被过度解释     Rebuttal 夸大结论       Evidence Checker 和人工审批

  Critic 与 Author        错误未被发现            确定性检查与独立人工审查
  共享盲区                                        

  匿名性扫描漏检          双盲违规                多种扫描 + 人工检查

  Agent 获得发布权限      误发或越权              独立 Publisher 和最小权限
  ------------------------------------------------------------------------------

------------------------------------------------------------------------

# 16. 第一版开发 Backlog

建议按以下顺序实现，不要同时启动所有模块。

## P0：基础状态内核

-   [ ] 建立 Python 项目结构和 CLI。
-   [ ] 定义 `config.yaml`。
-   [ ] 定义 Issue / Task / Run / Evidence Schema。
-   [ ] 实现 `events.jsonl`。
-   [ ] 实现状态转移校验。
-   [ ] 实现原子写入和文件锁。
-   [ ] 实现状态快照重建。
-   [ ] 编写基础单元测试。

## P1：Review 与 Triage

-   [ ] 接入 OpenReview 只读 API。
-   [ ] 保存原始 Review JSON。
-   [ ] 实现增量拉取和去重。
-   [ ] 实现 Issue Extraction Prompt。
-   [ ] 实现跨 Reviewer 聚类。
-   [ ] 实现人工确认 Issue。
-   [ ] 实现 Issue 与原始 Review 的追溯关系。

## P2：Response Draft

-   [ ] 实现 Clarification / Writing / Empirical 路由。
-   [ ] 实现回复草稿生成。
-   [ ] 实现 Reviewer 逐条覆盖检查。
-   [ ] 实现字符限制检查。
-   [ ] 实现 LaTeX 引用检查。
-   [ ] 实现匿名性扫描。
-   [ ] 输出 Audit Report。

## P3：实验内环

-   [ ] 定义 Task Specification YAML。
-   [ ] 实现 Protocol Hash 和 Lock。
-   [ ] 实现 Worktree 创建与回收。
-   [ ] 实现本地 Task Queue。
-   [ ] 实现 GPU Lock。
-   [ ] 实现进程监控和超时清理。
-   [ ] 实现有限重试。
-   [ ] 实现 Run Manifest 和日志归档。
-   [ ] 实现 Morning Digest。

## P4：Evidence 与发布

-   [ ] 实现 Evidence 登记。
-   [ ] 实现 Evidence Validation。
-   [ ] 实现 Claim-Evidence Mapping。
-   [ ] 实现论文修改 Diff。
-   [ ] 实现 Author / Critic。
-   [ ] 实现 Human Approval。
-   [ ] 实现独立 Publisher。
-   [ ] 完成端到端测试。

------------------------------------------------------------------------

# 17. 第一版的明确交付定义

第一版应交付一个可以在单篇真实论文项目中使用的本地工具，而不是一个完整科研平台。

**必须完成：**

1.  Review 拉取和原始快照。
2.  Issue 拆解、聚类和状态追踪。
3.  回复草稿生成。
4.  基础 Linter 和 Audit Report。
5.  Task Specification。
6.  至少一个可运行的本地实验执行流程。
7.  Run Manifest 和原始结果归档。
8.  人工审批前的完整预览。

**第一版可以暂缓：**

-   自动发布 OpenReview。
-   自动轮询所有 Discussion。
-   复杂多 Agent 协作。
-   通用 Claim 自动发现。
-   分布式 GPU 调度。
-   Web UI。
-   完全自主研究方向探索。

## 最终产品定义

本项目不是一个"自动写 Rebuttal 的 Agent"，也不是一个"自动跑实验的 Coding
Agent"。

它是一个：

**以文件和 Git 为基础、以结构化任务为执行单元、以可追溯 Evidence
为科研依据、以人工审批为安全边界的 Research Harness。**

Rebuttal
是第一个落地场景。长期目标是将其发展为能够支持研究问题拆解、实验规划、受控执行、证据积累和结论审查的通用科研基础设施。

工程策略：

> 先可靠地自动化已知工作（A），再让系统能够发现未知缺口（B），最终将这些能力抽象为通用研究工作流（C）。
