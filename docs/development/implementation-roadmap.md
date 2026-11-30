# 实施路线图与里程碑

本文记录分阶段设计与验收规划，不作为当前交付状态清单；已实现的阶段见[项目 README](../../README.zh-CN.md#演进路线图)。

> **对应原设计稿章节：** 第 13、16、17 章  
> **核心策略：** 严格按 Phase 逐阶段交付，先做稳本地单论文可用的 v1（Phase 0–3 / 4），再演进至主动科研诊断（Phase 5）与通用 Research Harness（Phase 6）。**禁止并行铺开所有高阶模块。**

---

## 1. 里程碑全景依赖图

```text
Phase 0: 项目骨架与状态内核 (P0)
   │
   ├──▶ Phase 1: Rebuttal MVP 外环闭环 (P1 + P2)
   │       │
   └──▶ Phase 2: Sleep-Mode 实验引擎内环 (P3)
           │
           ▼
        Phase 3: Evidence 管理与回复一致性 (P4 前半)  ◀── [v1 核心交付里程碑]
           │
           ▼
        Phase 4: 完整审批流、Author/Critic 与独立 Publisher (P4 后半)
           │
           ▼
        Phase 5: 主动科研诊断（Claim-Driven，阶段 B）
           │
           ▼
        Phase 6: 通用 Research Harness（Plugin 抽象，阶段 C）
```

---

## 2. 第一版（v1）详细交付规划（Phase 0 – Phase 4）

### Phase 0：项目骨架与状态内核（对应 Backlog P0）

- **目标**：建立可靠的 File-First 底座，暂不接入 OpenReview、LLM 或 GPU。
- **交付模块**：`pyproject.toml`、`models/*`、`state/*`、`controller/{project,issue_ctrl}.py`、`cli/{main,issue_cmd}.py`、基础单测与架构分层测试。
- **任务清单**：
  - [ ] 初始化 Python `src/` 包结构、`ruff`/`mypy`/`pytest` 配置与 Typer CLI 骨架。
  - [ ] 实现 `.rebuttal/` 工作区初始化（`rebuttal init`）与 `config.yaml` Schema 校验。
  - [ ] 实现 `Issue`、`TaskSpec`、`RunManifest`、`Evidence`、`Claim`、`ApprovalRecord`、`StateEvent` Pydantic v2 模型。
  - [ ] 实现 `events.jsonl` 追加写入、`filelock` 封装与 `tmp + fsync + os.replace` 原子写入。
  - [ ] 实现实体状态机校验与 `rebuttal state rebuild` 快照重建。
  - [ ] 编写单元测试与故障注入用例 **FI-02、FI-03**。
- **验收标准**：可创建/查询/流转 Issue；非法状态转移被拒；并发写入不覆盖；删除 `state/*.json` 后可从 `events.jsonl` 完整重建。
- **本阶段不做**：OpenReview API、任何 LLM 调用、实验运行。

---

### Phase 1：Rebuttal MVP 外环（对应 Backlog P1 + P2）

- **目标**：在真实论文项目中跑通 `Review Ingestion → Triage → Draft → Linter Audit → Local Preview`。
- **交付模块**：`outer_loop/{ingestion,triage,drafting,linters}`、`cli/{review_cmd,draft_cmd}.py`。
- **任务清单**：
  - [ ] 封装 OpenReview 只读客户端与本地离线 Mock 源，落盘不可变 `raw_reviews/snapshot_*`。
  - [ ] 实现增量拉取去重与 `rebuttal review diff`。
  - [ ] 实现 Triage 结构化契约校验（强制原文引用 `original_quote` 校验）、跨 Reviewer 聚类与三路路由。
  - [ ] 实现 `rebuttal issue confirm` 人工确认门。
  - [ ] 实现回复草稿生成辅助与 `ResponseBlock` 映射。
  - [ ] 实现确定性 Linter：字符数限制、Reviewer/Issue 覆盖率、基础引用检查、匿名性扫描与 `audit_report.md`。
  - [ ] 实现 `rebuttal preview` 本地人工预览导出。
- **验收标准**：能从真实或 Mock Forum 拉取审稿；原文与 Agent 总结清晰分离；Linter 能精准捕获预设超字数、漏答、匿名性线索问题；**系统中不存在任何自动发布代码路径**。
- **本阶段不做**：自动实验执行、OpenReview 写入。

---

### Phase 2：External Agent Orchestration 基础与 Sleep-Mode 实验引擎内环（对应 Backlog P3）

- **目标**：建立 RebuttalFlow 的**外部 Coding Agent 适配与调度底座**（可调度 Claude Code / Codex / Mock / Manual），并与内环实验引擎打通，让 RebuttalFlow 能在 Protocol Lock、Worktree 隔离、敏感路径守卫和本地 GPU 预算约束下，**编排外部 Coding Agent 实现/修复实验代码并自动运行补充实验**。
- **交付模块**：`adapters/*`、`orchestrator/{dispatcher.py,task_flow.py}`、`inner_loop/{protocol,isolation,scheduler,runner,digest}`、`controller/{task_ctrl,run_ctrl}.py`、`cli/{task_cmd.py,agent_cmd.py}`。
- **任务清单**：
  - [ ] 实现 `AgentAdapter` 协议与核心适配器：`ClaudeCodeAdapter`、`CodexAdapter`、`MockAgentAdapter`、`ManualHandoffAdapter`（纯子进程 CLI 契约，零 LLM SDK），内置命令白名单、敏感环境变量脱敏与进程组超时清理。
  - [ ] 实现 `orchestrator/dispatcher.py` 与不可变 `AgentDispatchRecord` 归档（`.rebuttal/dispatches/`），支持打包上下文、拉起外部 Agent 并记录审计事件。
  - [ ] 实现 `task_spec.yaml` 创建、校验、Canonical `protocol_hash` 计算与 Protocol Lock。
  - [ ] 实现敏感路径（`sensitive_paths`）与 `allowed_edit_paths` Git diff 守卫。
  - [ ] 实现 Git Worktree 创建/清理与 Run 独立输出目录、环境快照采集。
  - [ ] 实现 `orchestrator/task_flow.py`：编排「Worktree → 调度外部 Coding Agent 实现代码 → 后置 diff 守卫 → 排队运行 → 允许工程错误时的有界修复调度」。
  - [ ] 实现本地 Task Queue、`nvidia-smi` 探测（可 Mock）、GPU 文件锁与僵尸锁回收。
  - [ ] 实现子进程监控、超时进程组清理（`os.killpg`）、CUDA OOM 识别与有限重试。
  - [ ] 实现 `RunManifest` 不可变归档与 `morning_digest.md` 生成。
  - [ ] 编写 Fake Agent CLI + Toy Experiment 集成测试与故障注入用例 **FI-04、FI-06、FI-07、FI-10**。
- **验收标准**：能端到端编排 Mock/Fake Coding Agent 在独立 Worktree 中修改 Toy 实验代码并执行；敏感环境变量不会泄漏给外部 Agent；多 Task 不冲突；GPU 不重复分配；超时可清理进程组；Agent 无法静默修改锁定协议或敏感路径；失败和负面结果完整保留。
- **本阶段不做**：跨全流程自动推进（`workflow run/resume` 放到 Phase 3）、分布式集群调度、自动论文修改、OpenReview 发布。

---

### Phase 3：Evidence 管理、回复一致性与端到端工作流编排（v1 交付节点）

- **目标**：打通内环实验结果到外环回复论点的可信证据链，并补齐跨外环/内环的阶段编排器（`orchestrator/workflow.py`），完成 **v1 可交付外部编排框架**。
- **交付模块**：`inner_loop/evidence`、`outer_loop/paper`、`orchestrator/workflow.py`、`controller/evidence_ctrl.py`、`cli/{evidence_cmd.py,workflow_cmd.py}`。
- **任务清单**：
  - [ ] 实现 `Evidence` 登记与确定性完整性校验（`protocol_hash` 一致性、种子完整性、公平对照检查）。
  - [ ] 实现描述性统计汇总与 Markdown / LaTeX `booktabs` 表格生成。
  - [ ] 实现 `Claim` 轻量数据结构与 `Claim-Evidence` 人工确认映射。
  - [ ] 实现 `rebuttal paper compile`（`latexmk`、`.aux` 标签解析、`pdf_hash`、`latexdiff`）。
  - [ ] 补齐 `evidence_ref_linter`、`latex_ref_linter`、`version_sync_linter`。
  - [ ] 实现 `orchestrator/workflow.py` 与 `rebuttal workflow run / resume`：将外环（Ingestion → Triage Dispatch → HITL Confirm → Draft Dispatch → Audit）与内环（Task Dispatch → Experiment Run → Evidence）串联为可断点恢复的编排流，遇人工审批门自动暂停。
  - [ ] 跑通[工程验证](verification-and-testing.md)第 5 节的 **Golden E2E 验收用例** 与故障注入 **FI-01、FI-05**。
- **v1 明确交付标准**：
  - 全部实验性回复 Claim 均绑定 `validated` Evidence 或显式标为无证据。
  - 失败/不完整 Run 无法自动升级为 `validated`。
  - 回复引用的表格/章节可在最新 PDF `.aux` 中验证，且草稿与 PDF 版本一致。
  - 支持完整本地预览与人工审批前检查。

---

### Phase 4：Full Rebuttal Automation & Isolated Publisher

- **目标**：补齐对抗审校、强 Hash 绑定审批与独立权限的正式发布能力。
- **交付模块**：`controller/approval_ctrl.py`、`publisher/*`、`cli/publish_cmd.py`、可选 `mcp/` 适配层。
- **任务清单**：
  - [ ] 实现 Author / Critic 双角色多轮审查记录与最终 Audit Report。
  - [ ] 实现绑定 `(content_hash, pdf_hash)` 的一次性审批单（`rebuttal approval create`）及修改后自动失效机制。
  - [ ] 实现独立凭证环境下的 `Publisher Service` 与 `--dry-run` 预检。
  - [ ] 实现发布回执持久化与 Discussion 阶段增量轮询通知。
  - [ ] 通过故障注入 **FI-08、FI-09** 后再解锁正式写入开关。
  - [ ] （可选）在 CLI 稳定后暴露只读与受控 MCP Adapter 工具。

---

## 3. 长期演进路线（Phase 5 – Phase 6）

### Phase 5：Proactive Research Diagnosis（阶段 B：从审稿驱动走向 Claim 驱动）
- 从论文正文自动提取核心 `Claim` 并绑定章节/表格/公式。
- 实现 Claim Coverage 分析，主动识别证据不足或相互矛盾的薄弱点。
- 生成可证伪的研究假设与区分性实验 / 反例测试 `TaskSpec` 草案，经人工确认后交由内环执行。
- 严格保留并报告证伪原 Claim 的负面结果。

### Phase 6：General Research Harness（阶段 C：通用科研基础设施）
- 将 Rebuttal 抽离为标准 `Workflow Plugin`，底层内核（Project Context、Research Question/Issue、Task Spec & Protocol Lock、Execution Backend、Run Tracking、Evidence Management、Claim Mapping、Audit & Approval）保持统一。
- 通过新 Plugin 逐步支持：Paper Reproduction、Ablation Study、Baseline Comparison、Robustness Evaluation、Error Analysis 与 Hypothesis Testing。
