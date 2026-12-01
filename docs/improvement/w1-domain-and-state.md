# 改进专题 1：项目中心数据模型、实体关系与失效规则（Phase W1）

> **对应规划章节：** [v0.2 规划 §6 & §9 (Phase W1)](../design/integrated-rebuttal-workspace-v0.2.md)  
> **关联现有规范：** [数据模型与状态](../development/data-models-and-state.md) · [系统架构](../development/architecture.md)  
> **设计原则：** 复用现有 `models/`、`state/`、`controller/` 基础设施；只对当前 Schema 真正缺失的概念建模；保持与现有 `.rebuttal/` 事件日志 100% 向后兼容。

---

## 1. 目标实体关系图（ERD）

把现有的散点实体升级为一张显式可追溯的**项目关系网**，支持「多对多」与「状态回流」：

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
    ManuscriptChange }o--|| PaperBuild : verified_by
    ResponseBlock }o--o{ Issue : answers
    ResponseBlock }o--o{ ResponseStrategy : follows
    ResponseBlock }o--o{ Claim : states
    ResponseBlock }o--o{ Evidence : cites
    ResponseBlock }o--o{ ManuscriptChange : references
    ResponseBlock ||--o{ ApprovalRecord : gated_by
```

---

## 2. 具体模型演进方案（基于现状精准增量）

### 2.1 `RebuttalProject` 项目元信息（扩展 `config.yaml` / 新增 `project.json`）

- **现状**：`src/rebuttalflow/models/config.py` 中 `ProjectConfig` 仅有 `project_name`、`venue`、`openreview`、`paths`、`sensitive_paths`、`resources`、`agents`。
- **改进**：新增轻量模型 `models/project.py::ProjectManifest`（持久化于 `.rebuttal/project.json`，同时可由配置/事件推导）：
  - `schema_version: Literal["1.0"] = "1.0"`
  - `project_id: Text`（稳定唯一标识，首次 `init` 或迁移生成）
  - `paper_title: Text | None = None`
  - `venue: Text | None = None`
  - `forum_id: Text | None = None`
  - `deadline: AwareDatetime | None = None`（用于 Overview 倒计时与优先级排序）
  - `active_snapshot_id: Text | None = None`
  - `active_workflow_stage: Text | None = None`
  - `created_at / updated_at: AwareDatetime`
- **不重复存储**：`paper_root`、`code_root`、`agents` 等仍以 `config.yaml` 为唯一配置源，Overview 读取时合并展示，不复制字段。

### 2.2 `IssueCluster`（升级 `Issue.cluster` 自由字符串为一等实体）

- **现状**：`models/issue.py::IssueDescription.cluster` 仅为 `Text | None`。
- **改进**：新增 `models/cluster.py::IssueCluster`：
  - `cluster_id: str`（如 `CL001`）
  - `title: Text`
  - `summary: Text`
  - `issue_ids: list[Text]`（至少 1 个有效 Issue）
  - `shared_context: Text | None = None`（跨 Reviewer 共同关切背景）
  - `status: Literal["proposed", "confirmed", "merged", "split", "archived"]`
  - `version: int = Field(ge=1)`
  - `human_confirmed: bool = False`
- **不变量**：聚类绝不覆盖、合并或隐藏单条 `Issue` 及其不可变的 `original_quote` 与 `source_note_id`。旧工作区中仅带字符串 `issue.cluster` 的记录在重放或读取时自动映射为只读兼容聚类视图。

### 2.3 `Issue` 增强显式处置结论（Disposition）

- **现状**：`IssueStatus` 已有 `new` → `triaged` → `planned` → `in_progress` → `evidence_ready` → `drafted` → `audited` → `approved` → `submitted` → `closed`（以及 `blocked` / `needs_human_review` / `rejected`），但缺少「最终是如何回应这条意见的」语义标签。
- **改进**：在 `Issue` / `VersionedIssue` 上新增可选字段（兼容旧事件）：
  - `disposition: Literal["existing_evidence", "clarified", "new_analysis", "new_experiment", "partially_addressed", "limitation_acknowledged", "not_addressed"] | None = None`
  - `disposition_reason: Text | None = None`（当 `partially_addressed` / `limitation_acknowledged` / `not_addressed` 时必填）
  - `active_strategy_id: Text | None = None`
  - `cluster_id: Text | None = None`（与历史 `cluster` 字段平滑兼容）

### 2.4 `ResponseStrategy`（核心新增实体）

- **现状**：缺失。目前 Triage 只能填一段自由文本 `response_strategy` 和三选一 `route`。
- **改进**：新增 `models/strategy.py::ResponseStrategy`：
  - `strategy_id: str`（如 `STR001`）
  - `issue_ids: list[Text]`（支持单 Issue 或整个 `cluster_id` 对应的一组 Issue）
  - `cluster_id: Text | None = None`
  - `strategy_type: Literal["clarification", "writing", "analysis", "experiment", "limitation", "mixed"]`
  - `rationale: Text`（为什么选这个策略，而非默认补实验）
  - `existing_evidence_refs: list[Text]`（直接引用已有论文段落、表格、或已导入 `results.yaml` / `Evidence`）
  - `required_actions: list[StrategyAction]`（结构化动作清单：类型、描述、是否需要新 `TaskSpec`、预估成本/风险）
  - `linked_task_ids: list[Text]`
  - `expected_outcome: Text`
  - `risks_or_caveats: list[Text]`
  - `status: Literal["proposed", "confirmed", "in_progress", "needs_revision", "completed", "superseded", "rejected"]`
  - `version: int = Field(ge=1)`
  - `supersedes_strategy_id: Text | None = None`（保留完整修订历史，支持实验无结论后修订策略）
  - `human_decision: HumanDecision | None = None`（记录 `actor`、`decided_at`、`reason`）
- **状态机约束**：
  - Agent 只能创建 `proposed` 策略，禁止直接置为 `confirmed` 或 `completed`。
  - 当关联 `TaskSpec` 失败或产生负面/不确定 `Evidence` 时，Controller 将当前策略流转为 `needs_revision`，提示生成新版本策略（`supersedes_strategy_id` 指向旧策略），**绝不覆盖历史策略**。

### 2.5 `ManuscriptChange`（显式关联论文修改与 Git/LaTeX）

- **现状**：`PaperBuild` 只记录一次编译结果，`ResponseBlock.paper_edit_locations` 只是字符串列表。
- **改进**：新增 `models/manuscript.py::ManuscriptChange`：
  - `change_id: str`（如 `MC001`）
  - `issue_ids: list[Text]`
  - `claim_ids: list[Text]`
  - `strategy_ids: list[Text]`
  - `summary: Text`
  - `base_commit: Text`
  - `result_commit: Text | None = None`
  - `changed_paths: list[Text]`
  - `diff_ref: Text | None = None`（指向 `.rebuttal/manuscript/changes/MC001.diff`）
  - `build_id: Text | None = None`（指向已编译的 `PaperBuild`）
  - `status: Literal["proposed", "applied", "compiled", "verified", "stale", "reverted"]`
  - `version: int = Field(ge=1)`

### 2.6 `ResponseBlock` 关系补强

在现有 `models/response.py::ResponseBlock` 与 `DraftInput` 上增量扩展（全部提供默认空列表以保证向后兼容）：
- `strategy_ids: list[Text] = Field(default_factory=list)`
- `manuscript_change_ids: list[Text] = Field(default_factory=list)`
- `disposition_summary: dict[Text, Text] = Field(default_factory=dict)`（可选，用于显式说明每条涵盖 Issue 的处置方式）

### 2.7 动态研究反馈与跨问题影响模型（衔接 Adaptive Loop）

为支撑新证据产出后的策略重评估与跨 Reviewer 影响扩散，在 `models/adaptation.py` 中新增两个轻量模型（完整字段与状态规则见 SSOT 专题 [Adaptive Research-to-Rebuttal Loop](adaptive-feedback-loop.md#3-新增核心数据模型与状态契约)）：
- `ImpactAnalysisReport`：由 `state/impact.py::analyze_impact()` 确定性计算，记录触发源、受影响的 Reviewer 列表、受影响的 `Issue / Cluster / Strategy / Claim / ManuscriptChange / ResponseBlock / Audit / Approval` 及潜在跨 Reviewer 矛盾。
- `StrategyReevaluation`：记录基于新证据对既有 `ResponseStrategy` 的重评估结论（`still_valid | needs_additional_task | needs_strategy_pivot | blocked_needs_human`）、对各关联 `Claim` 的作用（`supports | weakens | refutes | inconclusive`）、指向的新版替代策略 ID 与人类确认记录，确保旧策略仅置为 `superseded` 而不被覆盖。

---

## 3. 确定性依赖、影响分析与陈旧（Staleness）推导规则

不引入重型通用 DAG 调度引擎，而是提供两个无副作用纯函数：`state/impact.py::analyze_impact()`（单次变更的跨问题影响扩散）与 `state/staleness.py::evaluate_staleness(projection) -> StalenessReport`（全局陈旧状态推导），由 `Projection` 确定性算出以下失效关系，供 CLI、MCP、Audit 与 UI 统一消费：

| 上游变更事件 | 下游受影响对象 | 推导结果（Stale Reason） | 解除条件 |
| --- | --- | --- | --- |
| 新 `ReviewSnapshot` 中某 `source_note_id` 的内容 Hash 变化 | 关联 `Issue`、其 `ResponseStrategy`、覆盖该 Issue 的 `ResponseBlock` | `review_updated` | 人工重新确认 Issue 并在需要时更新策略/草稿 |
| `TaskSpec.protocol_version` 升级或 `protocol_hash` 变化 | 旧协议下的 `Evidence`、引用该 Evidence 的 `Claim` 与 `ResponseBlock` | `protocol_superseded` | 新协议运行产出新 `validated` Evidence 并更新引用 |
| `Evidence` 更新或新增削弱/反驳证据（`weakens` / `refutes` / `inconclusive`） | 关联 `ResponseStrategy`、全部共享该证据的跨 Reviewer `Issue` / `Claim` / `ResponseBlock`、既有 `AuditReport` | `evidence_changed` / `cross_reviewer_drift` | 完成 `StrategyReevaluation` 人工确认 + 同步更新全部受影响草稿 + 重新 Audit |
| `ResponseStrategy` 被新版替代（`superseded`） | 引用旧策略的 `ManuscriptChange`、`ResponseBlock`、`AuditReport` | `strategy_superseded` | 更新关联论文改动与回复草稿至新版策略并重新 Audit |
| 新增 `ManuscriptChange` 或 `PaperBuild.pdf_sha256` 变化 | 引用旧 `build_id` / 旧 `pdf_hash` 的 `ResponseBlock`、`ApprovalRecord` | `manuscript_changed` | 重新编译/更新草稿绑定 `pdf_hash` + 重新 Audit |
| `ResponseBlock` 文本或版本变更 | 对应 `ApprovalRecord`、`CriticRecord` | `draft_modified` | 重新 Audit + 重新签发一次性审批 |

---

## 4. 状态存储、事件日志与兼容迁移

### 4.1 事件类型扩展（`models/events.py`）

保留全部既有 `entity_type`，增量扩展：
- `entity_type` 增加：`"project"`, `"cluster"`, `"strategy"`, `"manuscript_change"`（或统一收口在新的 `workspace` 批处理事件，建议按实体拆清以利于时间线展示与 UI Activity 过滤）。
- 快照投影 `state/snapshot.py::Projection` 按需写出（仅当存在对应事件时落盘，保持现有空工作区行为不变）：
  - `state/clusters.json`
  - `state/strategies.json`
  - `state/manuscript_changes.json`
  - 可读产物目录：`.rebuttal/clusters/`、`.rebuttal/strategies/`、`.rebuttal/manuscript/changes/`。

### 4.2 向后兼容与迁移保证

1. **只读兼容**：旧版 `.rebuttal/state/events.jsonl`（不含新事件）在升级后无需手动迁移即可 `replay()`、`status`、`audit`、`workflow resume`。
2. **惰性/显式迁移命令**：新增 `rebuttal project migrate [--dry-run]`（可选）：
   - 为旧工作区补建 `project.json`；
   - 将旧 `Issue.cluster` 字符串提升为 `proposed` 状态的 `IssueCluster`；
   - 将旧 `Issue.response_strategy` + `route` 提升为 `proposed` 状态的 `ResponseStrategy`（保留原文本）。
3. **引用完整性校验**：在 `controller/` 写入时强校验所有引用 ID（`issue_ids`、`cluster_id`、`strategy_ids`、`task_ids`、`evidence_ids`、`claim_ids`、`manuscript_change_ids`）必须存在且未处于非法状态，杜绝悬空引用。

---

## 5. W1 验收与测试清单

- [ ] **单元测试**：`ProjectManifest`、`IssueCluster`、`ResponseStrategy`、`ManuscriptChange` Schema 校验与非法字段拒绝（`extra="forbid"`）。
- [ ] **状态机与版本冲突测试**：`expected_version` 乐观锁冲突返回退出码 3；禁止 Agent 越权确认策略。
- [ ] **事件重放与崩溃恢复**：删除 `state/*.json` 后执行 `rebuttal state rebuild`，所有新增实体与关联关系 100% 一致恢复。
- [ ] **旧工作区兼容测试**：直接加载 `tests/fixtures/` 中的现有工作区样本，所有历史集成测试与故障注入测试全量通过。
- [ ] **陈旧推导测试**：覆盖上表 5 类上游变更场景，`evaluate_staleness()` 输出确定性的 stale 列表与原因码。
