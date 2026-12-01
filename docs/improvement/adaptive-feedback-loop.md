# 改进专题：Adaptive Research-to-Rebuttal Loop（动态研究反馈与策略调整）

> **核心思想：** RebuttalFlow 不仅执行预先制定的 Rebuttal 计划，还根据新产生的研究证据，动态重新评估回应策略、分析跨 Reviewer 影响，并级联调整实验任务、论文修改、回复草稿与审计状态，形成真正完整的 Workspace 闭环。  
> **归属原则（SSOT）：** 本文为「动态研究反馈与策略调整」闭环的唯一权威设计规范；实体扩展索引见 [W1 模型与状态](w1-domain-and-state.md)，工作流与接口契约见 [W2 工作流与接口](w2-workflow-and-interfaces.md)，UI 与评测体现见 [W3 工作台与评测](w3-workspace-ui-and-eval.md)。  
> **红线约束：** 严格遵守 [AGENTS.md](../../AGENTS.md) 架构不变量 #5（实验记录不可变，保留失败/负面结果）、#6（Protocol Lock 不可静默绕过）、#7（`Execution Validity ≠ Evidence Validity ≠ Claim Support`）与 #2（Controller 独占状态写入）。

---

## 1. 为什么需要动态反馈闭环

在真实科研 Rebuttal 中，实验与分析并不是「按计划跑完就能直接填表」的线性流水线：
- 一个原本打算「证明方法更鲁棒」的新实验，可能只在某些条件下成立、甚至在无序/高噪声条件下得出相反结论；
- 一份新产出的 `Evidence` 往往同时关联多个 Reviewer 的 `Issue`、`Claim` 与 `ResponseBlock`；
- 如果只修改其中一封回复而忘了更新另一位评审的回复、忘了修改论文主张，或仍沿用旧的 `AuditReport`，就会造成**跨 Reviewer 自相矛盾**与**论文—回复脱节**。

因此，RebuttalFlow 在「新 `Evidence` 登记 / 校验 / 人工核验」之后，引入四段式 **Adaptive Research-to-Rebuttal Loop**：

```mermaid
flowchart TD
    E["新 Evidence 产出或更新\n(经确定性完整性校验 + 人工核验)"] --> P3["3. Cross-issue Impact Analysis\n(确定性图遍历: 识别受影响的 Issue / Cluster /\nStrategy / Claim / ManuscriptChange / ResponseBlock)"]
    P3 --> P1["1. Strategy Re-evaluation\n(基于最新证据重新评估原 ResponseStrategy 是否仍成立)"]
    P1 --> P2["2. Evidence-driven Adaptation\n(判断证据对原 Claim 的作用: supports / weakens / refutes / inconclusive\n选择适配路径，拒绝强行维护原观点)"]
    P2 --> D{"人类确认适应性决策\n(HITL Gate)"}
    D -->|原策略仍成立| KEEP["保持策略有效\n继续下游修稿/起草"]
    D -->|需补充实验或分析| NEW_TASK["生成新版本 Strategy (supersedes 旧版)\n创建新 TaskSpec / 升级 Protocol 版本"]
    D -->|削弱或推翻原主张| REFRAME["生成新版本 Strategy (如降级为 qualified / limitation)\n更新 Claim 映射 (记录 contradicting_evidence_ids)"]
    NEW_TASK --> P4["4. Downstream Revision & Invalidation\n• 保留旧 Strategy 与历史修订记录\n• 标记受影响 ManuscriptChange / ResponseBlock 为 stale\n• 将既有 AuditReport / Approval 标记失效待重跑"]
    REFRAME --> P4
    KEEP --> P4
    P4 --> REV["更新 ManuscriptChange 与 ResponseBlock\n重新执行跨 Reviewer Consistency Audit"]
```

---

## 2. 四大核心机制详细设计

### 2.1 Strategy Re-evaluation（策略重评估）

当关联某 `TaskSpec` 或 `Issue` 的新 `Evidence` 落盘（或实验失败 / 超时 / 校验被拒）后，系统**不会直接跳过到草稿起草**，而是自动触发策略重评估节点：

- **输入上下文包**：
  - 原 `ResponseStrategy`（目标、预期结果 `expected_outcome`、假设与风险）；
  - 新产出的 `Evidence`（指标表、完整性报告、异常/偏差说明）以及失败或负面 `RunManifest`；
  - 关联的 `Issue` 原文引文（`original_quote`）与论文当前 `Claim`。
- **评估输出（结构化提案，经人类确认）**：
  - `verdict`：
    - `still_valid`：原策略继续成立，可按原计划推进修稿与回复；
    - `needs_additional_task`：原方向可行，但证据尚不充分，需要追加新的 `analysis` 或 `experiment` 任务（若改协议须走 Protocol 版本升级）；
    - `needs_strategy_pivot`：原策略不再成立，必须切换 `strategy_type`（例如从 `experiment` 转为 `limitation` 或 `mixed`）并收敛主张；
    - `blocked_needs_human`：存在超出自动化边界的学术分歧，暂停交由作者定夺。
  - `rationale`：对照 `expected_outcome` 与实测证据说明为何维持或调整策略。
  - `recommended_actions`：新增任务草案、协议修订建议或策略替代草案。

### 2.2 Evidence-driven Adaptation（证据驱动的回应适配）

严格区分「证据有效性（确定性检查）」与「对主张的支撑力度（学术判断 + 人工确认）」，防止 Agent 为迎合原观点而粉饰或忽略反例：

| 证据对原 Claim 的影响 (`claim_impact`) | 系统强制约束 | 推荐适配路径 |
| --- | --- | --- |
| **`supports`（支持）** | 关联至 `Claim.supporting_evidence_ids`，校验协议与种子完备 | 维持或细化原策略，按范围准确写入回复与论文 |
| **`weakens`（削弱 / 条件受限）** | 同时记录支持与限制条件，禁止在回复中宣称无条件优势 | 修订 `ResponseStrategy` 为限定适用边界（qualified claim），同步调整论文表述与回复 |
| **`refutes`（推翻 / 反例）** | 强制写入 `Claim.contradicting_evidence_ids`；**禁止隐藏或丢弃该 Run/Evidence** | 触发策略转向（如 `limitation` / 修正原结论 / 补充边界分析），要求回复与论文诚实披露反例并修订主张 |
| **`inconclusive`（无定论 / 运行失败）** | 禁止将失败或不完整 Run 标为 `validated` | 回流至策略规划：决定补充受控分析/新协议实验，或显式标为 `partially_addressed` / `not_addressed` 并附原因 |

> **关键原则**：Agent 可以基于证据起草 `AdaptationProposal`，但最终的 `claim_impact` 确认与策略转向属于高影响学术判断，必须经由具名人类在 HITL Gate 确认。

### 2.3 Cross-issue Impact Analysis（跨问题影响分析）

**由纯确定性 Python 图遍历完成（不依赖 LLM 记忆或猜测）**，确保「一份证据牵动的所有上游与下游对象零遗漏」：

当触发事件发生（新 `Evidence`、`Claim` 变更、或 `Strategy` 修订）时，执行 `state/impact.py::analyze_impact(projection, trigger_entity_type, trigger_entity_id) -> ImpactAnalysisReport`：

1. **向前/横向扩散（识别受影响范围）**：
   - 从 `Evidence` → 找到来源 `TaskSpec` → 找到全部 `linked_issue_ids` 以及同属的 `IssueCluster`；
   - 从 `Evidence` → 找到所有在 `supporting_evidence_ids` 或 `contradicting_evidence_ids` 中引用它的 `Claim`；
   - 从上述 `Issue` / `Cluster` / `Claim` → 定位所有受影响的 `ResponseStrategy`、`ManuscriptChange`、以及覆盖这些 Issue/Claim/Evidence 的所有 `ResponseBlock`（跨多位 Reviewer！）；
   - 找到绑定了这些 `ResponseBlock` 或旧 `PaperBuild` 的 `AuditReport` 与 `ApprovalRecord`。
2. **跨 Reviewer 矛盾预防**：
   - 明确列出「同一 `IssueCluster` 或同一 `Claim` 涉及哪些不同的 Reviewer（例如 R1 与 R3）」；
   - 当某份回复已按新证据修订、而另一位 Reviewer 的 `ResponseBlock` 仍停留在旧版本策略或旧 `Claim` 立场时，自动将其标为 `stale (cross_reviewer_drift)` 并在确定性 Linter / Audit 中阻断提交，避免两封信自相矛盾。

### 2.4 Downstream Revision & Invalidation（下游联动修订与失效管理）

一旦策略重评估被确认或影响分析识别出受影响对象，Controller 原子执行下游联动与历史保留：

1. **保留完整历史（Append-Only & Supersede，永不覆写）**：
   - 旧 `ResponseStrategy` 状态置为 `superseded`（只读归档），新策略通过 `supersedes_strategy_id` 形成可追溯版本链；
   - 所有历史 `RunManifest`、`Evidence`、`ManuscriptChange`、`ResponseBlock` 草稿与 `StrategyReevaluation` 记录完整保留在 `.rebuttal/` 与 `events.jsonl` 中。
2. **级联标脏与失效（Deterministic Invalidation）**：
   - 受影响的 `ManuscriptChange` 标记为 `stale`（或提示创建新的论文修改记录并重新触发 `PaperBuild` 编译）；
   - 受影响的 `ResponseBlock` 标记为 `stale`，在 `project_next_actions` 中自动生成「修订对应 Reviewer 草稿」任务，并将新的策略、反驳证据与论文改动摘要注入起草上下文；
   - 既有 `AuditReport` 标记为过期（`audit_passed = False` / `stale_reason = "downstream_revision_required"`），必须重新跑通全量确定性审计；
   - 任何引用旧草稿或旧 `pdf_hash` 的 `ApprovalRecord` 立即自动失效（复用现有 `approval_ctrl` 强 Hash 绑定机制）。

---

## 3. 新增核心数据模型与状态契约

以下纯 Pydantic v2 模型（Layer 0，零 IO）将纳入 `src/rebuttalflow/models/adaptation.py`（并在进入编码前同步至 `docs/development/data-models-and-state.md`）：

### 3.1 `ImpactAnalysisReport`（确定性影响分析快照）

```python
class ImpactedItem(BaseModel, extra="forbid"):
    entity_type: Literal["issue", "cluster", "strategy", "claim", "manuscript_change", "response_block", "audit", "approval"]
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
    action_required: Literal["reevaluate_strategy", "update_claim", "revise_manuscript", "revise_draft", "rerun_audit", "reapprove"]

class ImpactAnalysisReport(BaseModel, extra="forbid"):
    schema_version: Literal["1.0"] = "1.0"
    impact_id: Text
    trigger_entity_type: Literal["evidence", "claim", "strategy", "manuscript_change", "review_snapshot"]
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
    claim_impacts: dict[Text, ClaimImpact]  # claim_id -> supports|weakens|refutes|inconclusive
    verdict: ReevaluationVerdict
    rationale: Text
    proposed_strategy_id: Text | None = None  # 若需转向，指向新生成的 proposed ResponseStrategy
    proposed_task_ids: list[Text] = Field(default_factory=list)
    status: Literal["proposed", "confirmed", "rejected"] = "proposed"
    human_decision: HumanDecision | None = None
```

### 3.3 Controller 与事件边界

- 新增只读计算：`state/impact.py::analyze_impact()` 与 `state/staleness.py::evaluate_staleness()`（无副作用，可由 `Projection` 确定性重算）。
- 新增 Controller 写入入口（`controller/adaptation_ctrl.py`）：
  - `propose_reevaluation(...)`：Agent 或系统提交 `StrategyReevaluation` 提案（校验 `expected_version` 与引用完整性）；
  - `confirm_reevaluation(...)`：**仅限具名人类**确认重评估结果；在单次加锁事务内原子完成：
    1. 记录确认事件；
    2. 如需转向，将旧 `ResponseStrategy` 置为 `superseded` 并激活新策略；
    3. 依据 `ImpactAnalysisReport` 将受影响的下游 `ManuscriptChange`、`ResponseBlock`、`Audit`、`Approval` 标记为过期/待重审；
    4. 更新 `project_next_actions` 队列，指引下一步修稿、补实验或重起草。

---

## 4. 统一接口与工作台集成点

1. **CLI 与 MCP 工具扩展**（纳入 [W2 统一接口平面](w2-workflow-and-interfaces.md)）：
   - 只读：`evaluate_evidence_impact`（运行确定性跨问题影响分析，列出所有受影响的 Reviewer、Issue、Strategy、ManuscriptChange 与 ResponseBlock）；
   - 提案：`propose_strategy_reevaluation`（提交重评估与适应性策略提案）；
   - 人类确认：`rebuttal strategy reevaluate-confirm <reevaluation_id> --actor human:<name> --expected-version <v>`。
2. **Workspace UI 集成**（纳入 [W3 工作台设计](w3-workspace-ui-and-eval.md)）：
   - 在 **Research** 视图中核验新 `Evidence` 时，右侧上下文抽屉实时展示 **Impact Preview**（「这份结果将影响 R1、R3 的 2 条 Issue、1 条策略、2 份草稿与当前 Audit」）；
   - 在 **Issues & Strategies** 视图中支持查看 **策略演进时间线（v1 → superseded → v2）**，清晰展示「因为哪份证据而改了策略」。
3. **Orchestrator 闭环驱动**：
   - `orchestrator/workflow.py` 在每次 `Evidence` 完成核验（或任务失败归档）后，强制经过 `impact_analysis → strategy_reevaluation → human_confirm` 检查点，再允许进入 `paper` / `draft` / `audit` 阶段。

---

## 5. 验收与故障测试清单

- [ ] **策略重评估测试**：分别注入 `supports`、`weakens`、`refutes`、`inconclusive` 四类新证据，验证系统准确进入对应适配分支，且 `refutes` / `inconclusive` 绝不会绕过重评估直接进入回复终稿。
- [ ] **跨 Reviewer 影响扩散测试**：构造 R1 与 R3 共享同一实验证据的场景；更新证据后，验证 `analyze_impact()` 精准识别两封回复与对应 `ManuscriptChange`，仅修改 R1 而不改 R3 时，Audit 必拦截 `cross_reviewer_drift`。
- [ ] **级联失效与历史保留测试**：确认策略转向后，旧 `ResponseStrategy` 保持 `superseded` 且历史字段不可变，既有 `AuditReport` 与 `ApprovalRecord` 立即失效，删除 `state/*.json` 后 `rebuttal state rebuild` 能完整还原整个修订链。
- [ ] **权限隔离测试**：验证外部 Agent / MCP 调用只能提交 `proposed` 状态的 `StrategyReevaluation`，尝试直接确认策略转向或清除 `stale` 标记会被 Controller 拒绝。
