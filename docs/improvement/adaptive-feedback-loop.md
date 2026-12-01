# 改进专题：Adaptive Research-to-Rebuttal Loop（动态研究反馈与跨 Reviewer 防漂移）

> **核心思想：** 这是 RebuttalFlow 相比普通 Markdown Skill 最不可替代的护城河——无论实验是在本机 Worktree 跑完，还是在 Slurm 集群跑完通过 **BYOE** 导入，只要新证据产出，系统就用确定性图遍历算出它牵动的所有 Reviewer、论文改动与草稿；正常支持结果**不制造多余审批**，但一旦出现削弱、反例或无定论结果，立即触发 **Gate 2** 策略重评估并级联标脏下游，杜绝跨 Reviewer 自相矛盾。  
> **归属原则（SSOT）：** 本文为「动态研究反馈与策略调整」闭环的唯一权威设计规范；实体索引见 [W1 轻量内核与状态](w1-domain-and-state.md)，接口与 3 道门见 [W2 原生接口与闭环](w2-workflow-and-interfaces.md)，极简检查台与评测见 [W3 检查台与评测](w3-workspace-ui-and-eval.md)。  
> **红线约束：** 严格遵守 [AGENTS.md](../../AGENTS.md) 架构不变量 #5（保留失败/负面结果）、#6（Protocol Lock 不可静默绕过）、#7（`Execution Validity ≠ Evidence Validity ≠ Claim Support`）与 #2（Controller 独占状态写入）。

---

## 1. 为什么这是研究者真正害怕的高危痛点？

在 7 天高压 Rebuttal 中，最容易导致被拒稿的不是“缺一个仪表盘”，而是**研究结果变化引发的链式漂移**：
- 补做一组消融或噪声对照后，结果并没有完全支持原主张，甚至在部分条件下出现反例；
- 这组结果同时回答了 **R1** 和 **R3** 的问题，还牵动了论文里的 **Table 2**；
- 作者顺手改了 R1 的回复，却忘了更新 R3 的回复或忘了修正正文措辞，或者沿用了改稿前的旧审批——纯靠 Chat 记忆或 Markdown Skill 极难 100% 拦住这类事故。

因此，RebuttalFlow 在任何新 `Evidence`（本地受控运行 **或 BYOE 外部导入**）落盘后，运行四段式 **Adaptive Research-to-Rebuttal Loop**（遵循**异常驱动、低打扰**原则）：

```mermaid
flowchart TD
    E["新 Evidence 产出或 BYOE 外部导入\n(本地受控运行 或 Slurm/CSV 外部导入)"] --> P3["1. Cross-issue Impact Analysis (纯确定性)\n图遍历定位受影响的 Reviewer / Issue / Cluster /\nStrategy / Claim / ManuscriptChange / ResponseBlock"]
    P3 --> P2["2. Evidence-driven Classification\n评估对原 Claim 影响: supports / weakens / refutes / inconclusive"]
    P2 --> FAST{"是否支持原策略且无跨评审冲突?"}
    FAST -->|是 Supports 且无冲突| KEEP["低打扰放行: 核验后继续更新关联草稿与论文\n(不强制弹出策略转向审批)"]
    FAST -->|否 Weakens / Refutes / Inconclusive| P1["3. Strategy Re-evaluation 提案\n对照原 expected_outcome 生成 Adaptation 建议"]
    P1 --> G2{"Gate 2: 异常与策略转向确认\n(仅在此高风险节点要求人类拍板)"}
    G2 -->|补充实验或分析| NEW_TASK["生成新版本 Strategy (supersedes 旧版)\n创建新 TaskSpec / 升级 Protocol 或安排外部实验"]
    G2 -->|削弱或推翻原主张| REFRAME["生成新版本 Strategy (降级为 qualified / limitation)\n记录 Claim.contradicting_evidence_ids"]
    NEW_TASK --> P4["4. Downstream Revision & Invalidation\n• 旧 Strategy 置 superseded 永久留档\n• 跨 Reviewer 关联草稿与论文改动自动标 stale\n• 旧 AuditReport 与 ApprovalRecord 立即失效"]
    REFRAME --> P4
    KEEP --> P4
    P4 --> REV["同步更新受影响的 ManuscriptChange 与多封 ResponseBlock\n重跑 run_audit 清除 cross_reviewer_drift"]
```

---

## 2. 四大核心机制详细设计

### 2.1 Cross-issue Impact Analysis（纯确定性跨问题影响分析）

**由纯确定性 Python 图遍历完成（不依赖 LLM 记忆或猜测）**，确保「一份证据牵动的所有上游与下游对象零遗漏」：

当触发事件发生（新 `Evidence` 落盘或 BYOE 导入、`Claim` 变更、`Strategy` 修订、或 BYOM 同步新 `ManuscriptChange`）时，执行 `state/impact.py::analyze_impact(projection, trigger_entity_type, trigger_entity_id) -> ImpactAnalysisReport`：

1. **向前/横向扩散（识别全量受影响范围）**：
   - 从 `Evidence` → 找到来源 `TaskSpec` 或 `external_source.linked_issue_ids` → 找到全部关联 `Issue` 与同属 `IssueCluster`；
   - 从 `Evidence` → 找到所有在 `supporting_evidence_ids` 或 `contradicting_evidence_ids` 中引用它的 `Claim`；
   - 从上述 `Issue` / `Cluster` / `Claim` → 定位所有受影响的 `ResponseStrategy`、`ManuscriptChange`、以及覆盖这些对象的**跨 Reviewer `ResponseBlock`**；
   - 找到绑定了这些草稿或旧 `PaperBuild` 的 `AuditReport` 与 `ApprovalRecord`。
2. **跨 Reviewer 矛盾预防（`cross_reviewer_drift`）**：
   - 明确列出「同一 `IssueCluster` 或同一 `Claim` 涉及哪几位不同的 Reviewer（例如 R1 与 R3）」；
   - 当 R1 的回复已按新证据修订、而 R3 的 `ResponseBlock` 仍引用旧策略或旧 `Claim` 立场时，自动将其标为 `stale (cross_reviewer_drift)` 并在 `run_audit` 中阻断提交。

### 2.2 Evidence-driven Adaptation（低打扰 + 反例强拦截）

严格区分「证据来源/完整性（确定性检查）」与「对主张的支撑力度（学术判断）」，同时**避免把常规进展变成审批疲劳**：

| 证据对原 Claim 的影响 (`claim_impact`) | 人类介入级别 | 系统约束与推荐适配路径 |
| --- | --- | --- |
| **`supports`（支持且无冲突）** | **低打扰**（不强制中断） | 关联至 `Claim.supporting_evidence_ids`；若存在旧草稿则仅提示刷新引用，不强迫走策略重评估门 |
| **`weakens`（削弱 / 条件受限）** | **触发 Gate 2** | 强制记录支持与受限边界，禁止草稿宣称无条件优势；修订 `ResponseStrategy` 为限定适用范围（qualified claim）并同步改稿 |
| **`refutes`（推翻 / 反例）** | **触发 Gate 2** | 强制写入 `Claim.contradicting_evidence_ids`；**禁止隐藏或丢弃该 Run/Evidence**；触发策略转向（如 `limitation` / 修正结论），要求跨 Reviewer 诚实披露反例 |
| **`inconclusive`（无定论 / 运行失败）** | **触发 Gate 2** | 禁止将失败或不完整 Run 标为 `validated`；回流决定是否补做区分性任务，或显式标为 `partially_addressed` / `not_addressed` 并附原因 |

> **关键原则**：Agent 可通过 `propose_adaptation` 提交结构化重评估建议，但 `weakens / refutes / inconclusive` 下的策略转向属于高影响学术判断，必须经具名人类在 **Gate 2** 确认。

### 2.3 Strategy Re-evaluation（策略重评估）

仅在需要重评估时（负面/受限/无定论证据，或人类主动发起）生成 `StrategyReevaluation` 提案：
- **输入上下文包**：原 `ResponseStrategy`（目标与 `expected_outcome`）、新 `Evidence`（含 `provenance_kind`：`local_controlled` 或 `external_import`）及失败记录、关联 `Issue.original_quote` 与当前 `Claim`。
- **结构化结论 (`verdict`)**：
  - `still_valid`：原策略仍成立，补充限定说明后继续推进；
  - `needs_additional_task`：方向可行但证据尚不足，追加新的本地或外部 `analysis` / `experiment` 任务；
  - `needs_strategy_pivot`：原策略不再成立，切换 `strategy_type`（如 `experiment → limitation / mixed`）并收敛主张；
  - `blocked_needs_human`：存在超出自动化边界的学术分歧，暂停交由作者定夺。

### 2.4 Downstream Revision & Invalidation（下游联动失效与历史保留）

1. **永不覆写历史（Append-Only & Supersede）**：
   - 旧 `ResponseStrategy` 置为 `superseded`（只读归档），新策略通过 `supersedes_strategy_id` 保留完整演进链；
   - 所有失败/负面 `RunManifest`、`Evidence`（含 BYOE 外部结果）、旧草稿与 `StrategyReevaluation` 永久保留于 `.rebuttal/` 与 `events.jsonl`。
2. **级联标脏与失效（Deterministic Invalidation）**：
   - 受影响的 `ManuscriptChange` 与全部相关 Reviewer 的 `ResponseBlock` 自动标为 `stale`，并在 `project_status.next_actions` 中生成精准的「待同步修订项」；
   - 既有 `AuditReport` 立即失效，必须重跑 `run_audit`；
   - 引用旧正文或旧 `pdf_hash` 的 `ApprovalRecord` 自动失效（复用 `approval_ctrl` 强 Hash 绑定）。

---

## 3. 新增核心数据模型与状态契约

以下纯 Pydantic v2 模型（Layer 0，零 IO）纳入 `src/rebuttalflow/models/adaptation.py`（编码前同步至 `docs/development/data-models-and-state.md`）：

### 3.1 `ImpactAnalysisReport`（确定性影响分析快照）

```python
class ImpactedItem(BaseModel, extra="forbid"):
    entity_type: Literal[
        "issue",
        "cluster",
        "strategy",
        "claim",
        "manuscript_change",
        "response_block",
        "audit",
        "approval",
    ]
    entity_id: Text
    reviewer: Text | None = None
    reason: Literal[
        "direct_evidence_link",
        "shared_task_issue",
        "shared_cluster_issue",
        "claim_status_changed",
        "strategy_superseded",
        "manuscript_changed",
        "cross_reviewer_drift",
    ]
    action_required: Literal[
        "reevaluate_strategy",
        "update_claim",
        "revise_manuscript",
        "revise_draft",
        "rerun_audit",
        "reapprove",
    ]


class ImpactAnalysisReport(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    impact_id: Text
    trigger_entity_type: Literal[
        "evidence", "claim", "strategy", "manuscript_change", "review_snapshot"
    ]
    trigger_entity_id: Text
    affected_reviewers: list[Text]
    impacted_items: list[ImpactedItem]
    potential_conflicts: list[Text] = Field(default_factory=list)
    computed_at: AwareDatetime
```

### 3.2 `StrategyReevaluation`（策略重评估记录）

```python
ClaimImpact = Literal["supports", "weakens", "refutes", "inconclusive"]
ReevaluationVerdict = Literal[
    "still_valid",
    "needs_additional_task",
    "needs_strategy_pivot",
    "blocked_needs_human",
]


class StrategyReevaluation(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    reevaluation_id: Text
    strategy_id: Text
    strategy_version: int = Field(ge=1)
    trigger_evidence_ids: list[Text] = Field(min_length=1)
    impact_id: Text
    claim_impacts: dict[
        Text, ClaimImpact
    ]  # claim_id -> supports|weakens|refutes|inconclusive
    verdict: ReevaluationVerdict
    rationale: Text
    proposed_strategy_id: Text | None = None
    proposed_task_ids: list[Text] = Field(default_factory=list)
    status: Literal["proposed", "confirmed", "rejected"] = "proposed"
    human_decision: HumanDecision | None = None
```

### 3.3 Controller 与事件边界

- 只读计算：`state/impact.py::analyze_impact()` 与 `state/staleness.py::evaluate_staleness()`（无副作用，可随时从 `Projection` 重算，已在 W1 实现）。
- Controller 写入入口（`controller/domain.py::Domain`，已在 W1 实现）：
  - `Domain.propose_adaptation(...)`：Agent/MCP 提交 `StrategyReevaluation` 提案（校验 `expected_version`、绑定可重算 `impact_id` 与引用完整性）；
  - `Domain.confirm_adaptation(...)`：**仅限具名人类在 Gate 2 执行**，在单次加锁事务与单一事件内原子完成确认、旧策略置 `superseded`、激活替代策略以及使受影响下游进入待重审（`stale`）。

---

## 4. 轻量接口与极简检查台集成点

1. **CLI 与 MCP 工具（对齐 [W2 12 工具契约](w2-workflow-and-interfaces.md#21-紧凑的-12-个核心工具契约mcp-与-cli---json-11-映射)）**：
   - 只读：MCP `evaluate_impact` / CLI `rebuttal --json impact <entity_type> <entity_id>` 与 `rebuttal --json stale`；
   - 提案：MCP `propose_adaptation` / CLI `rebuttal adapt propose --file <json> --actor <actor>`；
   - Gate 2 人类确认：`rebuttal adapt confirm <reevaluation_id> --expected-version <v> --actor human:<name> --reason "<reason>"`。
2. **极简 3 视图检查台集成（对齐 [W3 极简检查台](w3-workspace-ui-and-eval.md)）**：
   - 在 **View 2: Impact & Evidence** 中查看任意本地或 BYOE 证据时，同屏高亮展示 **Impact Preview**（「此结果影响 R1、R3 的 2 条 Issue、1 处论文修改与 2 封草稿」）与策略演进链（`v1 → superseded → v2`），支持一键完成 Gate 2 确认。
   - 在 **View 3: Review & Submit** 中标红提示 `cross_reviewer_drift`，未清零前阻断 Gate 3 审批。

---

## 5. 验收与故障测试清单

- [x] **低打扰与高危拦截分流测试**：注入 `supports`（无冲突）验证不触发冗余 Gate 2 阻断；注入 `weakens` / `refutes` / `inconclusive` 验证必进 Gate 2，绝不绕过重评估直接进入终稿。
- [x] **BYOE + 跨 Reviewer 影响扩散测试**：构造 R1 与 R3 共享证据的场景，通过 `record_external_result`（BYOE）导入反例数据，验证 `analyze_impact()` 精准命中两位 Reviewer；仅修订 R1 而不改 R3 时，`run_audit` 必拦截 `cross_reviewer_drift`。
- [x] **级联失效与崩溃重建测试**：确认策略转向后，旧策略保持 `superseded` 不可变，既有 `AuditReport` 与 `ApprovalRecord` 立即失效，在事件已追加、快照尚未更新处注入故障，`rebuttal state rebuild` 可恢复审批失效且不改动事件历史。
- [x] **权限隔离测试**：验证外部 Agent / MCP 只能提交 `proposed` 状态的 `StrategyReevaluation`，尝试直接确认 Gate 2 或强制清除 `stale` 标记会被 Controller 拒绝。
