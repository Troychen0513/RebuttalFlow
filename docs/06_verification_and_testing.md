# 06. Harness 工程质量门禁、测试策略与故障注入规范

> **对应原设计稿章节：** 第 14、15 章  
> **适用对象：** 开发者、测试工程师、Coding Agent

---

## 1. Harness Engineering 开发纪律

开发一个给 Agent 使用的 Harness，其自身研发流程也必须贯彻 Harness 工程最佳实践：

1. **错误消息对 Agent 友好（Actionable Diagnostics）**：所有 Schema 校验错误、状态转移错误、Linter 失败和 Protocol Lock 拦截，必须返回结构化的「失败原因 + 违规字段/路径 + 建议修复动作」，避免模糊异常堆栈。
2. **确定性优先于 LLM 判断**：凡是能用确定性规则验证的（JSON Schema、状态机、Protocol Hash、Git diff 路径、LaTeX `.aux` 引用、字符数、Hash 一致性），一律用 Python 代码写死并配单元测试，不交给 Prompt 约束。
3. **架构适应度检查（Architectural Fitness Checks）**：在测试套件中加入静态 import 分层检查，确保 `01_architecture.md` 第 5 节的依赖 DAG 永不被破坏。
4. **测试与实现同步演进**：每个 Phase 结束前，必须跑通该 Phase 对应的单元测试、集成测试与故障注入用例，不允许跳过验证直接进入下一 Phase。

---

## 2. CI 与本地静态质量门禁

每次提交（PR / 阶段交付）必须全部通过以下自动化门禁：

| 门禁项 | 工具 | 标准 |
| --- | --- | --- |
| 代码规范与格式化 | `ruff check` & `ruff format --check` | 零 Warning、零 Error |
| 静态类型检查 | `mypy src/`（strict 或核心模块 strict） | 零类型错误 |
| 架构依赖检查 | `pytest tests/unit/test_architecture_layers.py` | 严格符合 Layer 0–5 单向 DAG（含 `adapters` / `orchestrator` 隔离与禁 LLM SDK 规则） |
| 单元测试 | `pytest tests/unit` | 100% 通过，核心 `state/` 与 `controller/` 覆盖率 ≥ 90% |
| 集成与故障测试 | `pytest tests/integration tests/fault_injection` | 100% 通过（离线可跑，无需真实 GPU 或外网） |

---

## 3. 测试金字塔详细规范

### 3.1 单元测试（`tests/unit/`）
必须覆盖以下核心能力：
- **Models & Schema**：合法/非法 `config.yaml`、`Issue`、`TaskSpec`、`RunManifest`、`Evidence`、`ApprovalRecord` 校验；`extra="forbid"` 拦截未知字段。
- **State Machine**：遍历所有合法转移与关键非法转移（如 `new → submitted`、`raw Evidence → validated` 绕过校验）。
- **Atomic IO & File Lock**：并发线程/进程竞争锁时的互斥性与超时行为；原子写入不产生半写文件。
- **Event Replay**：删除所有 `state/*.json` 后，仅凭 `events.jsonl` 重建完全一致的状态快照。
- **Protocol Hash**：字段顺序变化不影响 Hash；修改任意协议字段必然改变 Hash；敏感路径 glob 匹配准确性。
- **External Agent Adapters & Orchestrator**：`ClaudeCodeAdapter` / `CodexAdapter` 命令拼装与白名单校验、敏感环境变量（如 `OPENREVIEW_*`）脱敏校验、子进程超时进程组强杀、`AgentDispatchRecord` 归档，以及后置 `git diff` 守卫拦截越权编辑。
- **Linters**：字符计数边界、Issue 遗漏检测、未验证 Evidence 引用拦截、LaTeX `.aux` 解析、匿名性线索检测（含邮箱/GitHub/PDF 元数据 Mock）。
- **Evidence Validation**：缺失种子、混合不同 `protocol_hash`、存在 `NaN` 指标、硬件/精度不一致时的拦截逻辑。

### 3.2 集成测试（`tests/integration/`）
无需真实 OpenReview 账号或物理 GPU，全部使用本地 Fixture 驱动：
1. **Mock OpenReview 接入测试**：测试全量拉取、二次拉取去重、模拟 Reviewer 编辑 Note 后生成增量 Diff。
2. **Toy Experiment 执行测试**：在临时 Git 仓库中运行一个 2 秒完成的 Python Toy 脚本（模拟输出 `metrics.json`），验证 Worktree 创建/清理、Local Scheduler 排队、Mock `nvidia-smi` GPU 分配、Run Manifest 归档与 Morning Digest 生成。
3. **LaTeX 编译与引用一致性测试**：使用极简 Fixture `.tex` 文件（或 Mock `latexmk` 输出 `.aux`），验证正常编译、编译失败处理、以及回复中引用不存在表格编号时被拦截。
4. **Approval & Publisher 集成测试**：验证正常 dry-run 与 Mock 提交回执；验证修改草稿 1 个字符后旧审批单立即失效。
5. **独立回复证据审计**：无需初始化工作区即可复跑公开案例，对照报告原始数值、来源和输入 Hash；反例、缺失条件或单元格不得被跳过，重复输入键不得覆盖数据。

---

## 4. 故障注入测试矩阵（`tests/fault_injection/`）

以下 9 类高风险故障场景必须编写自动化故障注入测试，确保系统具备确定性恢复与安全阻断能力：

| 编号 | 故障场景 | 注入方式 | 期望系统行为 |
| --- | --- | --- | --- |
| **FI-01** | Agent 中途崩溃退出 | 在 Triage 或 Task 执行中途 kill 进程 | 已落盘状态无损坏，重启后可从 `.rebuttal/state/` 恢复继续 |
| **FI-02** | Controller 写快照中途崩溃 | Mock 在 `events.jsonl` 写入后、`os.replace` 前抛异常 | `state rebuild` 成功重建完整快照，旧 `.tmp` 文件被清理 |
| **FI-03** | 两个 Agent 并发更新同一 Issue | 双进程同时调用 Controller 更新同一 `issue_id` | 文件锁串行化处理，不静默覆盖，冲突方收到明确状态版本错误 |
| **FI-04** | GPU 锁未释放（僵尸锁） | 写入不存在 PID 的 `gpu_0.lock` | Scheduler 识别死进程并安全回收锁，记录审计事件 |
| **FI-05** | 任务跑完但日志/结果缺失 | Toy 脚本退出码为 0 但不写 `metrics.json` | Run 标记完整元信息；Evidence Validator 拒绝转为 `validated` |
| **FI-06** | 实验运行超时或 OOM | Toy 脚本 `sleep` 超时 / 输出 `CUDA out of memory` | 超时杀死整个进程组并释放 GPU 锁；OOM 按预算策略处理，不私改 `batch_size` |
| **FI-07** | 实验协议被静默篡改 | 锁定后修改 `task_spec.yaml` 或修改敏感路径文件 | Protocol Hash / Sensitive Path Guard 立即阻断，转入 `needs_human_review` |
| **FI-08** | OpenReview 超时或重复提交 | Mock 网络超时及重复调用 `submit` | 超时不误标为 `submitted`；同一审批单二次提交被幂等拦截 |
| **FI-09** | 审批后修改草稿或 PDF | 生成 `approval_001` 后改动草稿 1 个字 | Publisher 校验 `content_hash` 不匹配并拒绝发布，退出码非零 |
| **FI-10** | 被调度的外部 Coding Agent 挂起、越权或尝试读取凭证 | Fake Agent 脚本打印环境变量、超时挂起或修改 `sensitive_paths` | 敏感环境变量已被剥离；超时进程组被彻底清理；越权修改被后置 Guard 拦截并标为 `rejected_by_guard` / `needs_human_review` |

---

## 5. 端到端验收用例（Golden E2E Fixture）

在 `tests/fixtures/golden_rebuttal/` 中构造一组脱敏模拟审稿数据，至少包含 5 类典型问题：

1. **R1-Q1（Clarification）**：论文中已有定义但表述不清晰的问题。
2. **R1-W1（Empirical）**：要求补充新数据集/扩展性实验的问题。
3. **R2-W1（Empirical，跨 Reviewer 聚类）**：与 R1-W1 相似的扩展性关切（验证跨 Reviewer 聚类与共享 Task）。
4. **R2-Q1（Theory / Writing）**：要求补充理论假设说明的问题。
5. **R3-W1（Limitation）**：无法通过单次实验完全解决、需要诚实说明局限性的问题。

### E2E 验收闭环
```text
Import Mock Reviews
  → Triage & Cluster (5 Issues)
  → Human Confirm
  → Plan Tasks (Shared Empirical Task + Clarification + Writing)
  → Execute Toy Experiment (3 seeds)
  → Validate Evidence (E001)
  → Generate Response Drafts
  → Run Deterministic Linters & Audit Report
  → Human Approval Preview (No live OpenReview write)
```
全部步骤跑通且零未追溯 Claim、零非法状态转移、完整 `events.jsonl` 可重放，即满足 v1 端到端验收标准。
