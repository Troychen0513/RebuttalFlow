# RebuttalFlow 项目改进总纲（Lightweight Agent-Native Rebuttal Workspace）

> **目标：** 将 RebuttalFlow 打造为研究者在真实 7 天 Rebuttal 高压周期里**真正愿意用、5 分钟能上手、用完离不开**的 **轻量级、Agent 原生 Rebuttal 工作空间**。  
> **愿景基线：** [RebuttalFlow v0.2 轻量化产品与工程规划](../design/integrated-rebuttal-workspace-v0.2.md)（历史底座见 [v0.1 原始设计](../design/research-harness-v0.1.md)）。  
> **演进铁律：** **轻量化降低的是用户上手摩擦与认知负担，绝不放松底层确定性保障**——完整保留现有 File-First 状态内核、Controller 唯一写入口、8 条架构不变量与 Layer 0–5 单向依赖 DAG（见 [AGENTS.md](../../AGENTS.md) 与 [系统架构](../development/architecture.md)）。

---

## 1. 轻量化产品定位与三大差异化支柱

面对学术界文本规划框架（`Paper2Rebuttal`、`DRPG`、`RebuttalAgent`）和社区轻量 Skill 包的竞争，RebuttalFlow 不走「做重型 7 页面平台强迫用户迁移」的路线，而是以**零摩擦嵌入现有科研环境 + 硬核确定性防翻车能力**建立真实影响力：

1. **零摩擦渐进接入（3-Tier Progressive Adoption）**
   - **Tier 1（5 分钟见效，无需托管实验/LaTeX）**：导入评审意见与已有表格/草稿，30 秒拆解问题并运行覆盖率、数字溯源与跨 Reviewer 矛盾审计。
   - **Tier 2（核心日常入口：MCP + Thin Skill）**：直接插进用户每天在用的 **Codex / Claude Code / Cursor**，把 `.rebuttal/` 变成跨会话、跨工具的隐形项目大脑，不再反复复制粘贴评审记录。
   - **Tier 3（深度实证与强审计）**：按需启用 Protocol Lock、Git Worktree 隔离运行、极简 3 视图本地检查台与一次性内容 Hash 审批。
2. **外部工具友好（BYOE & BYOM 逃生口，零锁定）**
   - **BYOE（Bring Your Own Experiment）**：实验在实验室 Slurm 集群、Colab 或任意远程机器跑完？把 CSV/JSON/Markdown 结果一键导入为带外部来源标记的 `Evidence`，同样享受跨 Reviewer 影响分析与防夸大审计。
   - **BYOM（Bring Your Own Manuscript Edit）**：论文在 Overleaf 或本地手动修改？直接同步 Git diff 或登记变更段落，不强迫通过 RebuttalFlow 编辑 LaTeX。
3. **硬核护城河：Adaptive Research-to-Rebuttal Loop（反例驱动的跨 Reviewer 级联防漂移）**
   - 当新证据**削弱、推翻原主张或无定论**时，系统通过纯确定性 Python 图遍历自动算出它牵动的所有 Reviewer、Issue、Claim、论文改动与草稿（[动态反馈闭环](adaptive-feedback-loop.md)），自动标脏关联草稿（`stale` / `cross_reviewer_drift`）并阻断自相矛盾的提交。
   - **大幅降低认知税与审批疲劳**：底层 Schema 保持严密，但面向用户折叠为 **4 个直观概念（Issues / Plan / Evidence & Edits / Replies & Audit）** 和 **3 道自然决策门（Gate 1 批量计划确认 → Gate 2 异常/反例转向确认 → Gate 3 终稿内容 Hash 签发）**，常规无冲突流程不反复打断研究者。

```mermaid
flowchart TB
    subgraph Entry["低摩擦接入层 (Layer 5：迎合研究者现有工具)"]
        MCP["MCP Server + Thin Skill\n(P0 核心入口：Codex / Claude Code / Cursor)"]
        CLI["CLI (--json & 批量命令)\nrebuttalflow/cli (P0)"]
        UI["极简 3 视图本地检查台\nBoard / Impact & Evidence / Review & Submit (P1 可选)"]
    end

    subgraph Escape["外部工具无缝桥接 (零锁定)"]
        BYOE["BYOE：Slurm / CSV / JSON\n外部实验结果一键导入"]
        BYOM["BYOM：Overleaf / 本地 Git\n论文改动一键同步"]
        OR["OpenReview / 本地评审导入"]
    end

    subgraph Engine["项目协调与确定性防漂移引擎 (Layer 3-4)"]
        NEXT["Next-Action 引擎\n(3 道自然决策门 + 批量确认)"]
        LOOP["Adaptive Feedback Loop\n(跨 Reviewer 影响分析 + 策略重评估)"]
        EXEC["可选：受控本地执行\n(Protocol Lock + Worktree + Agent Adapters)"]
        PUB["独立 Publisher\n(物理隔离 + 内容 Hash 审批)"]
    end

    subgraph Core["确定性控制与 File-First 内核 (Layer 0-2)"]
        CTRL["Python Controller (唯一写入口)\n+ 依赖失效规则 & 版本校验"]
        STATE[".rebuttal/ File-First State\nevents.jsonl + Snapshots + Artifacts"]
    end

    MCP --> CTRL
    CLI --> CTRL
    UI --> CTRL
    BYOE --> CTRL
    BYOM --> CTRL
    OR --> CTRL
    CLI --> LOOP
    MCP -.调用只读/提案.-> LOOP
    LOOP --> NEXT
    LOOP --> EXEC
    CLI --> PUB
    EXEC --> CTRL
    CTRL --> STATE
```

---

## 2. 当前实现与验收边界

| 能力 | 可检查的实现或入口 | 本地验收范围 |
| --- | --- | --- |
| File-First 状态与来源 | `state/{snapshot,domain,impact,staleness}.py`、`controller/domain.py` | 旧日志兼容重放；原话不改写，人工决策版本化；既有论文、外部导入与本机受控 Run 分开记录。 |
| 原生接口 | `mcp/server.py`、`orchestrator/native.py`、`cli/onboarding.py` | 三类项目级配置、12 个 stdio 工具、移除已安装 Skill 后仍可运行；没有 MCP 确认或发布工具。 |
| 计划与反馈 | `controller/{plan,next_actions}.py`、`orchestrator/workflow.py` | 六类确认策略、共享任务、反例转向、上下文与 Digest；真实 CPU Run 后中断再恢复，无重复调度。 |
| 本地检查台 | `cli/inspector.py`、`website/public/inspector/` | 对一个持久化项目读写；仅 Gate 1/2、审计和本地导出，Gate 3 只核对。公开静态沙盒独立。 |
| 上手与评测 | [黄金样例](../../examples/lightweight_workspace_demo/) · [评测套件](../../examples/eval_harness/) | 六条意见、五类注入在 CLI/MCP 双路径完成。A/B/C 同材料、预算、盲评及计时脚手架已测；未做真实模型比较、陌生用户计时或公开部署。 |

---

## 3. 改进专题文档地图

| 专题文档 | 覆盖阶段 | 核心交付 |
| --- | --- | --- |
| [W1：轻量项目内核、BYOE/BYOM 与失效规则](w1-domain-and-state.md) | Phase W0 – W1 | `ProjectManifest`、`IssueCluster`、`ResponseStrategy`、`ManuscriptChange`、BYOE 外部证据来源标记、`analyze_impact()` / `evaluate_staleness()` 与兼容迁移 |
| [W2：Agent 原生接口（MCP/Skill）与轻量化闭环引擎](w2-workflow-and-interfaces.md) | Phase W2 – W3 | **P0 前置**：`src/rebuttalflow/mcp/`（~12 个紧凑工具）+ Thin Codex/Claude Skill + `compute_next_actions()` + Gate 1 批确认、Gate 2 人工转向与独立 Gate 3 + 策略驱动闭环与跨 Reviewer 审计 |
| [Adaptive Loop：动态研究反馈与跨 Reviewer 防漂移](adaptive-feedback-loop.md) | Phase W1, W3 | **Cross-issue Impact Analysis**、**Strategy Re-evaluation**、**Evidence-driven Adaptation（Gate 2）** 与 **Downstream Invalidation** 完整规范 |
| [W3：极简 3 视图本地检查台、5 分钟上手与对比评测](w3-workspace-ui-and-eval.md) | Phase W4 – W5 | `website/bridge` 持久化项目 API、3 视图检查台（`Board` / `Impact & Evidence` / `Review & Submit`）、黄金多评审样例、公平对比评测与痛点导向 README |

---

## 4. 实施优先级与阶段路线图（W0 – W5，用户采用优先）

与初版相比，**将「MCP + Thin Skill 零摩擦接入」从最后阶段大幅前置到 W2**，并将重型 UI 瘦身延后到 W4，确保尽早拿出真实研究者立刻能用的版本：

| 阶段 | 名称 | 优先级 | 状态 | 里程碑验收标准 |
| --- | --- | --- | --- | --- |
| **W0** | 轻量化产品契约与代码差距审计 | P0 | **已完成（本文档集）** | 确立 3 档渐进接入、4 概念心智、3 道自然决策门、BYOE/BYOM 逃生口与 W0–W5 路线图 |
| **W1** | 轻量项目内核、BYOE/BYOM 与影响/陈旧引擎 | P0 | **已完成（本地离线验收）** | 新增核心实体入事件日志并可重建；支持外部结果导入与 Git diff 同步；`analyze_impact` / `evaluate_staleness` 确定性运行；兼容全部旧工作区与单测 |
| **W2** | Agent 原生接入与导出 | P0 | **本地验收通过** | 12 工具、三种客户端配置、可移除 Thin Skill、文本导入、原子计划与严格导出；271 项回归通过。 |
| **W3** | 策略驱动反馈与跨评审审计 | P0 | **本地验收通过** | 6 类策略、4 种证据影响、共享任务，中断恢复无重复 Run / Dispatch；277 项回归通过。 |
| **W4** | 三视图本地检查台 | P1 | **本地验收通过** | 持久工作区、版本冲突、同源访问拒绝、Gate 1/2 与漂移拦截；7 项桥接测试及实际浏览器验证。 |
| **W5** | 合成演练、比较评测脚手架与上手指南 | P0/P1 | **工程交付；人测待做** | 双路径均覆盖 6/6 并导出内容相同的三封信；全量 282 项测试通过。[实测记录与未测指标](../../examples/eval_harness/offline-report.md)。 |

---

**本次最终本地门禁：** `pytest -q` 282 项通过；`pytest --cov` 282 项通过，`controller` 与 `state` 总覆盖率 94.03%（门槛 90%）；`ruff check .`、`mypy src`（116 个文件）、前端类型检查及构建均通过。另测 7 项 bridge 测试；Playwright 覆盖持久检查台以及静态沙盒 3 种视口、双语共 6 次演练，无浏览器错误或外部请求。未连接真实模型客户端，未向 OpenReview 发帖。

## 5. 改造期间不可违背的工程纪律

1. **禁止破坏现有测试门禁**：每个 Phase 合并前必须通过 `pytest -q`、`ruff check .`、`mypy src` 以及 `tests/unit/test_architecture_layers.py`。
2. **禁止引入第二事实源**：MCP Server 与本地 3 视图检查台都必须是 `.rebuttal/` 的只读视图 + Controller 写调用客户端，严禁新增 SQLite/浏览器本地数据库作为权威存储。
3. **严格遵守层边界与发布隔离**：`mcp/` 与 `bridge` 属于 Layer 5，严禁导入 `publisher/` 或绕过 Controller 写状态；正式提交只能经 Gate 3 内容 Hash 审批后由独立终端/Publisher 执行。
4. **CLI 与 Agent 双路径完整可用**：不强迫用户打开 Web UI；任何核心动作都可通过 CLI（`--json` / `--dry-run`）或 MCP/Skill 完成。
5. **严控复杂度膨胀**：新增任何用户可见字段、命令或确认门前，必须先回答「这会不会让 Deadline 前的研究者想放弃使用？」——能折叠成默认值的绝不让用户手动填，能合并为批量确认的绝不拆成逐条弹窗。
