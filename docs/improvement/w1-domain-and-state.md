# 改进专题 1：轻量项目内核、BYOE/BYOM 与失效规则（Phase W1）

> **对应规划章节：** [v0.2 轻量化规划 §3, §7 & §8 (Phase W1)](../design/integrated-rebuttal-workspace-v0.2.md)  
> **关联现有规范：** [数据模型与状态](../development/data-models-and-state.md) · [系统架构](../development/architecture.md)  
> **设计原则：** **底层严密、用户侧极简**——复用现有 `models/`、`state/`、`controller/`；只补齐跨 Reviewer 协作、BYOE/BYOM 逃生口与确定性失效分析真正必需的模型，保持与旧 `.rebuttal/` 100% 向后兼容。

---

## 1. 面向用户的 4 概念折叠 vs. 底层实体关系

为了避免 10+ 实体模型带来过高学习成本，**对外文档、CLI 摘要、MCP 工具与 UI 只暴露 4 个核心心智概念**，由底层类型化模型支撑确定性校验：

| 用户看到的 4 个概念 | 对应的底层持久化实体 | 用户需要关心的核心问题 |
| --- | --- | --- |
| **1. Issues（问题与聚类）** | `ReviewSnapshot`、`Issue`（含 `disposition`）、`IssueCluster` | 评审问了什么？哪些问题跨 Reviewer 重叠？ |
| **2. Plan（策略与任务）** | `ResponseStrategy`、`TaskSpec` | 每组问题怎么答（直答/改字/分析/补实验/局限）？哪些共享一个任务？ |
| **3. Evidence & Edits（证据与改稿）** | `RunManifest`、`Evidence`（本地受控或 **BYOE 外部导入**）、`Claim`、`ManuscriptChange`（支持 **BYOM**）、`PaperBuild` | 真实结果是什么（含反例）？论文改了哪几处？影响了哪些评审？ |
| **4. Replies & Audit（回复与防漂移审计）** | `ResponseBlock`、`ImpactAnalysisReport`、`StrategyReevaluation`、`AuditReport`、`ApprovalRecord` | 哪封草稿陈旧或跨评审自相矛盾？最终交哪一版？ |

```mermaid
erDiagram
    RebuttalProject ||--o{ ReviewSnapshot : tracks
    RebuttalProject ||--o{ Issue : contains
    RebuttalProject ||--o{ IssueCluster : groups
    RebuttalProject ||--o{ ResponseStrategy : plans
    RebuttalProject ||--o{ TaskSpec : schedules
    RebuttalProject ||--o{ ManuscriptChange : records
    RebuttalProject ||--o{ ResponseBlock : drafts

    ReviewSnapshot ||--o{ Issue : anchors
    IssueCluster }o--o{ Issue : groups
    ResponseStrategy }o--o{ Issue : addresses
    ResponseStrategy }o--o{ TaskSpec : triggers
    ResponseStrategy }o--o{ Evidence : cites_existing
    TaskSpec }o--o{ Issue : linked_issue_ids
    TaskSpec ||--o{ RunManifest : produces
    TaskSpec ||--o{ Evidence : yields
    Evidence }o--o{ Claim : supports_or_contradicts
    ManuscriptChange }o--o{ Issue : motivated_by
    ManuscriptChange }o--o{ Claim : updates
    ManuscriptChange }o--o| PaperBuild : optionally_verified_by
    ResponseBlock }o--o{ Issue : answers
    ResponseBlock }o--o{ ResponseStrategy : follows
    ResponseBlock }o--o{ Claim : states
    ResponseBlock }o--o{ Evidence : cites
    ResponseBlock }o--o{ ManuscriptChange : references
    ResponseBlock ||--o{ ApprovalRecord : gated_by
```

---

## 2. 具体模型增量（克制精简，零重复存储）

### 2.1 `ProjectManifest`（`.rebuttal/project.json`）

- **现状**：`ProjectConfig`（`config.yaml`）仅含环境与路径配置。
- **改进**：新增轻量模型 `models/project.py::ProjectManifest`（完整字段与重放契约以 [数据模型与状态 §6](../development/data-models-and-state.md#6-w1-项目关系与重放契约) 为准）：
  - `schema_version: Literal["1.0"] = "1.0"`
  - `project_id: Text`
  - `paper_title: Text | None = None`
  - `venue: Text | None = None`
  - `forum_id: Text | None = None`
  - `deadline: AwareDatetime | None = None`
  - `adoption_mode: Literal["audit_only", "agent_native", "full_harness"] = "agent_native"`（记录用户当前使用的轻量档位，允许随时无缝升级或降级）
  - `active_snapshot_id: Text | None = None`
  - `active_workflow_stage: Text | None = None`
  - `version: int = Field(ge=1)`
  - `created_at / updated_at: AwareDatetime`
- **不变量**：不复制 `config.yaml` 的路径与环境配置，避免双写漂移。

### 2.2 `IssueCluster` 与 `Issue.disposition`

- **`models/cluster.py::IssueCluster`**：升级现状 `Issue.cluster: str | None` 为一等实体（`cluster_id`、`title`、`summary`、`shared_context`、非空 `issue_ids`、`status: proposed | confirmed | merged | split | archived`、`version`、`human_confirmed`）。
  - **状态流转**：`proposed → confirmed / archived`，`confirmed → merged / split / archived`；进入终态时释放活动成员指针，但不删除任何 `Issue`；合并或拆分后的分组须单独提案并确认。
  - **绝不吞并原话**：每条 `Issue` 的 `original_quote` 与 `source_note_id` 永久不可变；支持在 **Gate 1** 与 Issue/Strategy 一起**批量确认**，不必逐个弹窗。
- **`Issue` 增量字段（全可选，兼容旧事件）**：
  - `disposition: Literal["existing_evidence", "clarified", "new_analysis", "new_experiment", "partially_addressed", "limitation_acknowledged", "not_addressed"] | None = None`
  - `disposition_reason: Text | None = None`（仅当 `partially_addressed` / `limitation_acknowledged` / `not_addressed` 时必填）
  - `cluster_id: Text | None = None`
  - `active_strategy_id: Text | None = None`

### 2.3 `ResponseStrategy`（核心计划实体，支持批量确认与版本演进）

- 新增 `models/strategy.py::ResponseStrategy`：
  - `strategy_id: str`（如 `STR001`）
  - `issue_ids: list[Text]`（单条 Issue 或跨 Reviewer 的整个 Cluster）
  - `cluster_id: Text | None = None`
  - `strategy_type: Literal["clarification", "writing", "analysis", "experiment", "limitation", "mixed"]`
  - `rationale: Text`（简明说明为何选该策略）
  - `existing_evidence_refs: list[Text] = Field(default_factory=list)`（直接引用原论文表格/章节或已有 `Evidence`，无需强行补实验）
  - `required_actions: list[StrategyAction] = Field(default_factory=list)`
  - `linked_task_ids: list[Text] = Field(default_factory=list)`
  - `expected_outcome: Text`
  - `status: Literal["proposed", "confirmed", "in_progress", "needs_revision", "completed", "superseded", "rejected"]`
  - `version: int = Field(ge=1)`
  - `supersedes_strategy_id: Text | None = None`（反例触发策略转向时保留旧版本历史，绝不覆写）
  - `human_decision: HumanDecision | None = None`
- **防审批疲劳约束**：支持 `confirm_plan_batch()` 一次性批量确认多条 Issue、Cluster 与 `ResponseStrategy`（Gate 1）。

### 2.4 BYOE（外部实验结果导入）扩展 `Evidence`

真实科研中，大量实验是在实验室多卡 Slurm 集群、Colab 或独立脚本中完成的，不应强迫所有实验都走本地 Worktree 才能进入工作空间。

- 在现有 `models/evidence.py::Evidence` 上增量支持来源区分（保持默认向后兼容）：
  - `provenance_kind: Literal["local_controlled", "external_import", "manuscript_existing"] = "local_controlled"`
  - `external_source: ExternalResultSource | None = None`（记录原文件路径 `source_path`、原字节 `file_sha256`、`imported_by`、`imported_at`、`environment_note` 如 `"slurm-a100-cluster"` 及关联 `linked_issue_ids`）
  - **来源互斥不变量**：`local_controlled` 必须绑定本地来源 `Run`、`Task` 与协议 hash；`external_import` 与 `manuscript_existing` 必须绑定 `external_source` 且**禁止携带**本地 `Run`、`Task` 或协议 hash。
- **科学严谨性红线（不变量 #7）**：
  - `external_import` / `manuscript_existing` 证据可以无摩擦进入 **跨 Reviewer 影响分析、陈旧检测与防数字越界审计**；
  - 系统与审计报告必须**显式标明**其来源（文件完整性不等于主张受支持），绝不伪装成 `local_controlled` 协议锁定运行产物。

### 2.5 BYOM（外部论文修改同步）`ManuscriptChange`

作者经常直接在 Overleaf 或本地编辑器里修改 `.tex`，无需强迫通过 RebuttalFlow 代理编辑：

- 新增 `models/manuscript.py::ManuscriptChange`：
  - `change_id: str`（如 `MC001`）
  - `issue_ids: list[Text]`
  - `claim_ids: list[Text] = Field(default_factory=list)`
  - `strategy_ids: list[Text] = Field(default_factory=list)`
  - `summary: Text`
  - `source_mode: Literal["git_sync", "manual_note", "agent_patch"] = "git_sync"`
  - `base_commit: Text | None = None`（可空；登记 Overleaf 手工摘要不需要 Git）
  - `result_commit: Text | None = None`
  - `changed_paths: list[Text] = Field(default_factory=list)`
  - `diff_ref: Text | None = None`
  - `build_id: Text | None = None`（可空；登记 Overleaf/手工摘要不需要本机 LaTeX）
  - `status: Literal["proposed", "applied", "compiled", "verified", "stale", "reverted"]`（仅当声称 `compiled` 或 `verified` 时才要求关联成功的 `PaperBuild` 编译记录，且 `verified` 需具名人类）
  - `version: int = Field(ge=1)`

### 2.6 `ResponseBlock` 与动态反馈模型

- **`ResponseBlock` 轻量增量字段**（默认空值，完全向后兼容）：
  - `strategy_ids: list[Text] = Field(default_factory=list)`
  - `manuscript_change_ids: list[Text] = Field(default_factory=list)`
  - `disposition_summary: dict[Text, Text] = Field(default_factory=dict)`
- **动态反馈模型（`models/adaptation.py`）**：`ImpactAnalysisReport` 与 `StrategyReevaluation`，完整字段与 Gate 2 规则见 SSOT 专题 [Adaptive Research-to-Rebuttal Loop](adaptive-feedback-loop.md#3-新增核心数据模型与状态契约)。

---

## 3. 确定性影响分析与陈旧（Staleness）推导引擎

这是 RebuttalFlow 相比普通 Markdown Skill 的核心技术壁垒——用纯 Python 确定性推导（无副作用、零 LLM 猜测）接管「牵一发而动全身」的记忆负担：

- `state/impact.py::analyze_impact(projection, trigger_entity_type, trigger_entity_id) -> ImpactAnalysisReport`
- `state/staleness.py::evaluate_staleness(projection) -> StalenessReport`

| 上游变更事件 | 下游自动标脏对象 | Stale 原因码 | 解除条件 |
| --- | --- | --- | --- |
| 新 `ReviewSnapshot` 中某 `source_note_id` 内容 Hash 变化 | 关联 `Issue`、`ResponseStrategy`、`ResponseBlock` | `review_updated` | 人类复核变动并更新相关策略/草稿 |
| `TaskSpec` 协议升级或 `protocol_hash` 变化 | 旧协议 `Evidence`、引用它的 `Claim` 与 `ResponseBlock` | `protocol_superseded` | 新协议产出 `Evidence` 并刷新引用 |
| 新增/更新 `Evidence`（本地运行或 **BYOE 导入**），尤其当 `claim_impact` 为 `weakens` / `refutes` / `inconclusive` | 关联 `ResponseStrategy`、全部共享该证据的跨 Reviewer `Issue` / `Claim` / `ResponseBlock`、既有 `AuditReport` | `evidence_changed` / `cross_reviewer_drift` | 完成 Gate 2 确认（如需要）+ 同步更新所有受影响 Reviewer 草稿 + 重跑 Audit |
| `ResponseStrategy` 被新版替代（`superseded`） | 引用旧策略的 `ManuscriptChange`、`ResponseBlock`、`AuditReport` | `strategy_superseded` | 更新关联改稿与草稿并重跑 Audit |
| 新增 `ManuscriptChange`（含 **BYOM 同步**）或 `PaperBuild.pdf_sha256` 变化 | 引用旧改动/旧 `pdf_hash` 的 `ResponseBlock`、`ApprovalRecord` | `manuscript_changed` | 核对受影响草稿一致性 + 重跑 Audit |
| `ResponseBlock` 正文或版本变更 | 对应 `ApprovalRecord`、`CriticRecord` | `draft_modified` | 重跑 Audit + 重新执行 Gate 3 审批 |

---

## 4. 事件日志与 100% 向后兼容

1. **事件扩展（`models/events.py`）**：按实体增量增加 `entity_type`（`"project"`, `"cluster"`, `"strategy"`, `"manuscript_change"`, `"reevaluation"`），快照仅在存在对应事件时按需落盘，不污染空工作区。
2. **零成本兼容旧项目**：现有 `.rebuttal/state/events.jsonl` 无需手动升级即可直接 `replay()`、`status`、`audit`、`workflow resume`；可选提供 `rebuttal project migrate [--dry-run]` 将历史字符串 `issue.cluster` 与 `issue.response_strategy` 平滑提升为新实体。
3. **严格引用完整性**：`controller/` 写入时校验所有外键 ID 合法性，杜绝悬空引用。

---

## 5. W1 验收与测试清单

- [x] **Schema 与向后兼容**：新增模型严格 `extra="forbid"`；直接加载现有 `tests/fixtures/` 与全部历史单测/故障测试 100% 通过。
- [x] **BYOE & BYOM 逃生口测试**：不配置 LaTeX、不启动 Worktree/GPU Runner，仅导入外部 CSV/JSON 结果与同步本地 Git diff，即可正确写入 `Evidence (external_import)` 与 `ManuscriptChange (git_sync)` 并进入审计。
- [x] **批量确认与乐观锁测试**：`confirm_plan_batch()` 单次原子事务完成 Gate 1 批量确认；版本冲突返回退出码 3；禁止 Agent 越权确认。
- [x] **确定性影响与陈旧测试**：覆盖上表 6 类上游变更（含 BYOE 负面结果影响 R1 与 R3），`analyze_impact()` 与 `evaluate_staleness()` 输出准确原因码。
- [x] **崩溃重建测试**：删除 `state/*.json` 后执行 `rebuttal state rebuild`，所有新增实体与关联关系 100% 一致还原。

对应测试：[模型与旧日志](../../tests/unit/test_workspace_w1.py)、[轻量工作区与 R1/R3 转向](../../tests/integration/test_lightweight_workspace.py)、[事件已提交但快照未落盘时的审批恢复](../../tests/fault_injection/test_workspace_decision_recovery.py)。
