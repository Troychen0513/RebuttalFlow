# 数据模型、状态机与 File-First 存储

> **对应原设计稿章节：** 第 3、4 章  
> **对应代码包：** `rebuttalflow.models`、`rebuttalflow.state`、`rebuttalflow.controller`

---

## 1. `.rebuttal/` 工作区目录契约

每篇论文项目在根目录（与 `src/`、`paper/`、`configs/` 同级）拥有独立的 `.rebuttal/` 目录。

```text
.rebuttal/
├── config.yaml                      # 项目、会议规则、资源预算、敏感路径与权限配置
├── README.md                        # 工作区自动生成的说明
├── raw_reviews/                     # 不可变原始审稿快照
│   ├── manifest.json                # 历次拉取记录索引
│   └── snapshot_YYYYMMDD_HHMMSS/    # 原始 JSON（禁止修改）
├── state/                           # Controller 独占写入的核心状态区
│   ├── .lock                        # 全局状态文件锁（filelock）
│   ├── events.jsonl                 # 追加式审计事件日志（唯一历史事实源）
│   ├── issues.json                  # Issue 当前状态快照
│   ├── tasks.json                   # Task 当前状态快照
│   ├── runs.json                    # Run 当前状态快照
│   └── approvals.json               # Approval 当前状态快照
├── issues/                          # 每个原子 Issue 的人类可读 Markdown 详档
│   └── <issue_id>.md                # 如 R2-W1.md
├── tasks/                           # 每个 Task 的协议与变更日志
│   └── <task_id>/
│       ├── task_spec.yaml           # 结构化任务协议（Protocol Lock 对象）
│       ├── task_notes.md            # Agent 执行笔记
│       └── changelog.md             # 协议变更与修复记录
├── runs/                            # 每次实际执行的不可变归档目录
│   └── run_YYYYMMDD_HHMMSS_<short>/
│       ├── manifest.json            # 完整可复现元信息
│       ├── command.txt
│       ├── stdout.log
│       ├── stderr.log
│       ├── metrics.json
│       └── artifacts/               # 大型产物可放路径引用，不进 Git
├── evidence/                        # 证据仓库
│   ├── index.json
│   └── <evidence_id>/
│       ├── evidence.json
│       ├── interpretation.md
│       └── tables/
├── claims/                          # 论文 Claim 及其证据映射
│   ├── claims.json
│   └── claim_map.md
├── results/                         # 汇总产物（tables / figures / summaries）
├── drafts/                          # 回复草稿（general_response.md / reviewer_*.md）
├── audits/                          # 确定性 Linter 与 Critic 审查报告
├── approvals/                       # 独立审批单 JSON 文件
├── dispatches/                      # 外部 Coding Agent 调度审计记录（上下文包、命令、退出码、日志与 diff 引用）
└── reports/                         # Morning Digest 等运行摘要
```

### Git 纳入策略（`.gitignore` 约定）
- **纳入 Git**：`config.yaml`、`state/events.jsonl`、`state/*.json`、`issues/`、`tasks/`、`runs/*/manifest.json`、`runs/*/metrics.json`、`evidence/`、`claims/`、`drafts/`、`audits/`、`approvals/`。
- **不纳入 Git**：`state/.lock`、`runs/*/artifacts/`（大型模型权重、中间张量、大日志）、临时 `.tmp` 文件、本地 GPU 锁文件。

---

## 2. 实体关系总览

系统禁止用单一 `issues.json` 混装问题、任务与结果，必须按生命周期拆分为 7 类核心实体（全部允许严格多对多映射）：

```text
ReviewSnapshot (1) ──< (N) Issue (N) >──< (N) Task (1) ──< (N) Run
                             │                 │                │
                             │                 └──> (N) Evidence <──┘
                             │                             │
                             └──> (N) ResponseBlock <──────┤
                                                           ▼
                                                     (N) Claim
ApprovalRecord ──> 绑定 (target_forum, content_hash, pdf_hash, response_block_ids)
```

---

## 3. 核心数据模型 Schema 规范（Pydantic v2）

所有模型统一要求：`extra="forbid"`（拒绝未知字段静默通过）、UTC ISO-8601 时间戳（`datetime`）、显式 `schema_version` 字段以便后续平滑迁移。

### 3.1 `ProjectConfig`（`.rebuttal/config.yaml`）
| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `schema_version` | `str` | 如 `"1.0"` |
| `project_name` | `str` | 论文项目标识 |
| `venue` | `VenueConfig` | 会议名、字符限制、匿名性规则、是否允许外部链接、人工核验标记 `verified_by_human: bool` |
| `openreview` | `OpenReviewConfig` | `forum_id`、`api_base`（仅只读配置，**禁止存写入密码/Token**） |
| `paths` | `PathsConfig` | `code_root`、`paper_root`、`main_tex`、`worktree_root` |
| `sensitive_paths` | `list[str]` | glob 列表（如 `src/models/**`、`src/loss/**`、`configs/**`），触及即触发人工审查 |
| `resources` | `ResourceConfig` | 默认最大 GPU 小时、单次最大 wall time、显存安全阈值、允许的 GPU ID 列表 |
| `agents` | `AgentsConfig` | 外部 Coding Agent 编排配置：默认适配器（`claude_code \| codex \| manual \| mock`）、按角色路由映射（如 `triage` / `coding` / `author` / `critic`）、白名单可执行命令、单次调度超时、环境变量脱敏前缀列表（`OPENREVIEW_*` 等） |

### 3.2 `Issue`
| 字段 | 类型 | 约束与说明 |
| --- | --- | --- |
| `id` | `str` | 唯一标识，推荐模式 `R<n>-<W|Q|C><m>`（如 `R2-W1`） |
| `review_id` | `str` | 对应审稿人标识（如 `reviewer_2`） |
| `source_note_id` | `str` | OpenReview 原始 Note ID（追溯锚点） |
| `original_quote` | `str` | **必填**，审稿原文摘录，严禁仅保留 Agent 改写 |
| `summary` | `str` | 一句话中文/英文摘要 |
| `concern` | `str` | Agent 对核心关切的解释（明确区分于原文） |
| `assumptions` | `list[str]` | 尚不确定的假设列表 |
| `type` | `IssueType` | `clarification \| empirical \| theory \| writing \| limitation \| reproducibility \| other` |
| `priority` | `Priority` | `critical \| high \| medium \| low` |
| `cluster` | `str \| None` | 跨 Reviewer 聚类标签（如 `scalability`） |
| `response_strategy` | `str \| None` | 规划后的响应策略 |
| `task_ids` | `list[str]` | 关联的 Task ID 列表 |
| `evidence_ids` | `list[str]` | 关联的已验证 Evidence ID 列表 |
| `response_block_id` | `str \| None` | 关联的回复块 ID |
| `status` | `IssueStatus` | 见第 4.1 节状态机 |
| `human_confirmed` | `bool` | 是否经人工确认 Triage 结果 |

### 3.3 `TaskSpec`（`tasks/<task_id>/task_spec.yaml`）
| 字段 | 类型 | 约束与说明 |
| --- | --- | --- |
| `task_id` | `str` | 如 `task_001` |
| `title` | `str` | 简短任务名（slug 友好） |
| `task_type` | `TaskType` | `empirical \| writing \| theory \| clarification \| reproduction \| data_check` |
| `linked_issue_ids` | `list[str]` | 至少关联 1 个 Issue（Phase 5 起可关联 Claim） |
| `objective` | `str` | 实验或工作目标 |
| `hypothesis` | `str \| None` | 可证伪假设（`empirical` 任务必填） |
| `protocol_version` | `int` | 协议版本号，从 `1` 开始递增 |
| `protocol_hash` | `str \| None` | 协议锁定后生成的 `sha256:...` 规范化哈希 |
| `code` | `CodeSpec` | `repository`、`base_commit`、`entrypoint`、`allowed_edit_paths` |
| `protocol` | `ProtocolSpec \| None` | `dataset`（含 version/checksum）、`baselines`、`variables`、`fixed_variables`、`metrics`、`seeds` |
| `budget` | `BudgetSpec` | `max_gpu_hours`、`max_wall_time_minutes`、`max_retries`、`max_gpu_memory_gb`、`gpu_count` |
| `acceptance_criteria` | `list[str]` | 明确的验收条件列表 |
| `human_approval` | `TaskApprovalPolicy` | `required_before_protocol_lock`、`required_for_protocol_change` |
| `worktree_path` | `str \| None` | 分配的独立 Git Worktree 路径 |
| `status` | `TaskStatus` | 见第 4.2 节状态机 |

### 3.4 `RunManifest`（`runs/<run_id>/manifest.json`）
| 字段 | 类型 | 约束与说明 |
| --- | --- | --- |
| `run_id` | `str` | 唯一且不可变，`run_YYYYMMDD_HHMMSS_<hex>` |
| `task_id` | `str` | 所属 Task |
| `protocol_version` | `int` | 执行时的协议版本 |
| `protocol_hash` | `str` | **必填**，绑定锁定协议 Hash |
| `git_commit` | `str` | 实际执行的 commit hash |
| `worktree_dirty` | `bool` | 工作区是否存在未提交改动 |
| `dataset_checksum` | `str \| None` | 数据集版本或校验和 |
| `config_checksum` | `str \| None` | 运行配置文件校验和 |
| `command` | `list[str]` | 精确执行命令参数数组 |
| `environment` | `EnvInfo` | Python、CUDA、驱动版本、关键依赖快照 |
| `gpu_allocation` | `list[dict]` | 分配的 GPU ID、型号、显存 |
| `seed` | `int \| None` | 本次运行随机种子 |
| `started_at` / `finished_at` | `datetime` | 起止时间 |
| `exit_code` | `int \| None` | 进程退出码 |
| `status` | `RunStatus` | 见第 4.3 节状态机 |
| `auto_repair_record` | `dict \| None` | 是否发生自动修复（含修复前 commit、diff 路径、是否触及敏感路径） |
| `metrics_path` | `str \| None` | 指向 `metrics.json` |

### 3.5 `Evidence`（`evidence/<evidence_id>/evidence.json`）
| 字段 | 类型 | 约束与说明 |
| --- | --- | --- |
| `evidence_id` | `str` | 如 `E001` |
| `source_run_ids` | `list[str]` | **非空**，支撑该证据的所有 Run ID（包含失败/负面 Run 的引用或说明） |
| `task_id` | `str` | 来源 Task |
| `protocol_hash` | `str` | 关联的协议 Hash（所有 `source_run_ids` 必须一致，否则拒绝通过） |
| `claim_ids` | `list[str]` | 关联的 Claim ID |
| `issue_ids` | `list[str]` | 关联的 Issue ID |
| `metrics` | `dict[str, Any]` | 汇总统计指标（均值、标准差、样本量 `n` 等） |
| `validation_status` | `EvidenceStatus` | `raw \| validating \| validated \| rejected \| superseded` |
| `validation_report` | `dict` | 各检查项的通过/失败详情 |
| `artifact_paths` | `list[str]` | Markdown/LaTeX 表格及图表路径 |
| `human_verified` | `bool` | 关键证据的人工确认状态 |

### 3.6 `Claim` & `ResponseBlock` & `ApprovalRecord` & `AgentDispatchRecord`
- **`Claim`**（`claims/claims.json`）：`claim_id`、`statement`、`paper_location`（章节/表/公式）、`claim_type`（`empirical | theoretical | methodological`）、`supporting_evidence_ids`、`contradicting_evidence_ids`、`confidence_status`、`unverified_assumptions`。
- **`ResponseBlock`**：`block_id`、`target_reviewer`、`issue_ids`、`draft_path`、`version`、`evidence_ids`、`paper_edit_locations`、`critic_report_path`、`audit_passed: bool`、`approval_id: str | None`。
- **`ApprovalRecord`**（`approvals/<approval_id>.json`）：`approval_id`、`target_forum`、`target_note_type`、`content_hash`（`sha256:...`）、`pdf_hash`（`sha256:...`）、`approved_by`、`approved_at`、`expires_at`、`used: bool`、`used_at`、`published_note_id`。
- **`AgentDispatchRecord`**（`dispatches/<dispatch_id>/manifest.json`）：`dispatch_id`、`role`（`triage | coding | repair | author | critic`）、`adapter`（`claude_code | codex | manual | mock`）、`target_entity_type`、`target_entity_id`、`working_dir`（如独立 Worktree 路径）、`context_bundle_path`、`expected_output_path`、`started_at`、`finished_at`、`exit_code`、`status`（`succeeded | failed | timed_out | rejected_by_guard`）、`diff_summary`、`guard_violations`。每次外部 Agent 调度不可变归档，并写入 `events.jsonl`。

---

## 4. 形式化状态机规范

所有状态转移必须由 `state/machines.py` 校验，任何未列出的转移一律抛出 `InvalidStateTransitionError` 并拒绝写入。每次合法转移必须附带 `reason` 和 `actor`。

### 4.1 Issue 状态机

主路径：
`new → triaged → planned → in_progress → evidence_ready → drafted → audited → approved → submitted → closed`

分支与回退路径：
- Phase 1 无实验结果的回复不经过 `evidence_ready`：仅当已人工确认且 Controller 实际登记了对应回复内容时，可从 `triaged` / `planned` / `in_progress` 转入 `drafted`。这不代表存在已验证 Evidence。`drafted → audited` 仅接受无 FAIL 的确定性审计，不允许手动状态命令代替。
- 任意非终态（`closed` 除外）可转入：`blocked`、`needs_human_review`、`rejected`。
- `blocked` / `needs_human_review` 经人工或条件解除后，可恢复至进入前的原状态或 `triaged` / `planned`。
- `drafted` / `audited` 若审查未通过或证据更新，可回退至 `in_progress` 或 `drafted`。
- `approved` 若关联草稿或 PDF Hash 发生变更，**必须自动失效并回退至 `drafted`**。

### 4.2 Task 状态机

`draft → validated → protocol_locked → queued → running → completed`

分支与守卫：
- `draft → validated`：必须通过 Pydantic Schema 校验。
- `validated → protocol_locked`：若 `required_before_protocol_lock=true`，必须有人工审批事件；锁定时计算并固化 `protocol_hash`。
- `running → failed | timed_out | aborted | needs_human_review`。
- `failed` 若未超出 `max_retries` 且属于允许自动修复的工程错误，可转回 `queued`；若触及敏感路径或协议变更，必须转入 `needs_human_review` 并升级 `protocol_version`（回到 `draft`）。

### 4.3 Run 状态机

`created → preparing → running → succeeded | failed | timed_out | aborted | needs_human_review`

- 终态集合 `{succeeded, failed, timed_out, aborted, needs_human_review}` **不可逆、不可覆盖**。

### 4.4 Evidence 状态机

`raw → validating → validated | rejected`；任意 `validated` 在新协议证据替代后可转为 `superseded`。
- 守卫：只有 `validation_report` 全部必检项通过且所有 `source_run_ids` 具有相同 `protocol_hash` 时，才允许进入 `validated`。

---

## 5. File-First 存储、并发与崩溃恢复协议

### 5.1 事件日志（`state/events.jsonl`）

每行一条独立 JSON，字段如下：

```json
{
  "event_id": "evt_01J...",
  "timestamp": "2026-11-29T07:20:00Z",
  "actor": "controller|agent:planner|human:alice",
  "entity_type": "issue|task|run|evidence|claim|response|approval",
  "entity_id": "R2-W1",
  "action": "state_transition|create|update|protocol_lock|approve",
  "old_state": "triaged",
  "new_state": "planned",
  "reason": "Linked task_001 for scalability experiment",
  "payload": {}
}
```

### 5.2 写路径原子性协议（Write Protocol）

Controller 执行任意状态变更时，必须严格按以下 6 步执行：

1. **获取文件锁**：对 `.rebuttal/state/.lock` 加独占锁（默认超时可配置，避免死锁）。
2. **读取与校验**：加载当前快照，通过 Pydantic 与状态机校验合法性。
3. **追加事件**：向 `events.jsonl` 追加一行并执行 `flush()` + `os.fsync()`。
4. **原子更新快照**：将新状态序列化写入同目录临时文件（如 `issues.json.<pid>.tmp`），执行 `flush()` + `os.fsync()`。
5. **原子替换**：调用 `os.replace(tmp_path, target_path)` 完成 POSIX 原子替换。
6. **释放文件锁**。

### 5.3 崩溃恢复与快照重建（Snapshot Rebuild）

- 若步骤 3 成功后、步骤 5 完成前进程崩溃，系统会检测到 `events.jsonl` 最新 `event_id` 领先于 `state/*.json` 中的 `last_event_id`。
- 提供确定性命令 `rebuttal state rebuild`（及 Controller 启动自检）：从头重放 `events.jsonl`，全量重建 `issues.json`、`tasks.json`、`runs.json`、`approvals.json`，并清理残留的 `.tmp` 文件。
- 若 `events.jsonl` 末尾因断电出现不完整截断行，恢复程序必须报错并提示人工检查，**绝不静默丢弃损坏事件**。

## 6. W1 项目关系与重放契约

轻量接入：清单的 adoption_mode 为 audit_only / agent_native（默认）/ full_harness。
Evidence 默认 local_controlled，必须存在来源 Run、Task、协议 hash。external_import 和
manuscript_existing 必须绑定 external_source（原文件路径、原字节 SHA-256、导入人、时间、
环境说明与 Issue 列表），禁止携带本地 Run、Task 或协议 hash；文件完整性不等于主张受支持。
BYOM 的 source_mode 为 git_sync / manual_note / agent_patch；base_commit、build_id 均可空，
登记手工摘要不需要 Git 或 LaTeX。Gate 1 以一次事件确认一批带版本的 Issue、Cluster、Strategy；
Gate 2 将具名决定、策略替代及失效作为同一事件投影，不把常规支持结果强制送审。

导入时归档原始 UTF-8 字节与来源 Hash；此类 Evidence 的 `validated` 仅代表文件完整性，
`validation_report.local_execution_verified=false`，`human_verified`、Claim 采纳仍是独立判断。
来源可显式附 claim_impacts，不从指标正负号推断主张。每项外部结果使用独立 ID。
多份证据共同重评时 impact_id 绑定排序后的全部报告，科学结论不同的结果应分开提案。
兼容边界：历史 Phase 1 的纯文本草稿仍可先登记文件型证据引用，原有审计负责在引用不存在时阻断；
带 W1 关联的草稿在登记时即核验外键。CLI 中 human:<name> 延续既有本地具名操作者约定，不是身份认证服务。
Git 同步只读一次 tracked diff（不含 .rebuttal），手工摘要不代表已经构建或核验。
CLI 示例见 [Use existing results and manuscript edits](../cli-guide.md#use-existing-results-and-manuscript-edits)。

- `project.json` 是项目清单的投影：project_id、paper_title、venue、forum_id、deadline、active_snapshot_id、active_workflow_stage、created_at、updated_at、version。路径、Agent、预算配置仍只属于 config.yaml。新建项目将一次性身份与创建时间作为 config 的初始化种子，保持空项目日志为空；旧项目显式迁移产生项目事件。清单元数据编辑记录为 project 事件，不能改身份与创建时间。
- Issue 增加可空的 cluster_id、active_strategy_id、disposition、disposition_reason。部分回应、承认局限、不回应必须附原因。保留原 cluster、response_strategy 与逐条引用锚点。只有确认操作才设置活动指针；提案不能替代人类决策。
- IssueCluster 记录标题、摘要、shared_context 与非空 issue_ids；proposed → confirmed/archived，confirmed → merged/split/archived。终态释放活动成员指针，不删除 Issue。合并或拆分后的分组单独提案并确认。
- ResponseStrategy 记录 issue_ids、可选 cluster_id、六类 strategy_type、rationale、existing_evidence_refs、required_actions、linked_task_ids、expected_outcome、risks_or_caveats、supersedes_strategy_id、human_decision。引用 Evidence 用实体 ID（或 evidence:ID）；论文段落/表格等保留为文本。proposed → confirmed/rejected；confirmed → in_progress/needs_revision/completed/superseded；in_progress → needs_revision/completed/superseded；completed/needs_revision 可被替代。新策略使用独立 ID；确认替代策略时在同一事件内归档前任并切换活动指针。
- ManuscriptChange 记录 issue_ids/claim_ids/strategy_ids、summary、base_commit/result_commit、changed_paths、diff_ref、build_id。proposed → applied → compiled → verified；applied/compiled/verified 可 stale/reverted，stale 可重新 applied 或 reverted。compiled/verified 需成功编译记录，verified 需具名人类。
- StrategyReevaluation/ImpactAnalysisReport 字段见[反馈契约 §3](../improvement/adaptive-feedback-loop.md#3-新增核心数据模型与状态契约)。重评提案必须绑定当前策略版本及可重算的影响报告；仅人类可 confirmed/rejected。确认转向在单一事件内激活替代策略并使受影响下游待重审，不创建任务、不调度 Agent。
- 写入携带 expected_version（新对象为 0，更新为当前对象版本；冲突退出 3）。proposed 可编辑，已确认策略的内容须通过新 ID 修订。草稿增加 strategy_ids、manuscript_change_ids、disposition_summary；新关系须在同一把锁下核对引用。
- 有相应事件才生成 state/{clusters,strategies,manuscript_changes,reevaluations}.json 及 clusters/、strategies/、manuscript/changes/、reevaluations/ 中的可读 JSON。旧日志直接可读；project migrate 按原标签分组、每个旧策略文本生成独立提案，不确认、不改历史。没有旧 route 时使用 mixed，不猜测实验需求。
- 新草稿注册事件携带 `source_scoped: true`：证据仍影响引用它的整封信，但不会因为信中并列另一条无关问题就获得该问题的归属。归属取自证据、任务、主张和确认的聚类。无此字段的历史事件保留原算法，确保当时保存的影响报告 ID 可重放。
- impact 按明确引用扩散，排序、报告 ID 与 computed_at 仅取决于重放输入；stale 输出 (entity_type, entity_id, reason, source_id)。理由包含 review_updated、protocol_superseded、evidence_changed、cross_reviewer_drift、strategy_superseded、manuscript_changed、draft_modified。比较提交顺序而非墙钟；失效不抹去失败证据、已用审批或历史草稿。

W2 的 `plan/propose` 把同一次提案的锚定 Issue、未锁定 Task、Cluster 和 Strategy 作为单个事件重放，校验不过不追加事件。它不能执行任何确认。独立的 `plan/confirm` 仍逐项检查具名操作者和乐观锁。现有待审策略的计划提案传入目标版本（已有版本 + 1）；改稿及回复命令则传入当前 expected_version。
