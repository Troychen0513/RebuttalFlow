# 内环：实验协议、隔离执行与证据管理

> **对应原设计稿章节：** 第 6、7 章  
> **对应代码包：** `rebuttalflow.inner_loop`（`protocol`、`isolation`、`scheduler`、`runner`、`evidence`、`digest`）

---

## 1. 内环端到端编排流

内环负责将「经验性实验任务（Empirical Task）」通过**外部 Coding Agent 编排 + 受控实验执行 + 确定性验证**转化为可复现、可审计、不可篡改的科研证据（Evidence）：

```text
Empirical Issue
  → Task Spec Draft (YAML)
  → Schema Validation
  → Protocol Lock (sha256 + 可选人工审批)
  → Create Isolated Git Worktree
  → [Orchestrator] Dispatch External Coding Agent (Claude Code / Codex / Manual)
      ↳ 受限上下文 + allowed_edit_paths + 超时/脱敏环境
  → Sensitive Path & Allowed Edit Path Guard (Git diff 校验)
  → Local Task Queue & GPU Scheduler (资源发现 + 独占锁 + 预算校验)
  → Subprocess Runner (监控 / 超时 / OOM / 有界修复调度)
      ↳ 允许的工程错误且未超 retry 上限 → 再次 Dispatch 外部 Coding Agent 修复 → 重跑 Guard
  → Immutable Run Archival (manifest + logs + metrics)
  → Evidence Validation (Execution ≠ Evidence ≠ Claim)
  → Table / Digest Generation & Update Issue
```

> **编排定位**：RebuttalFlow 本身不编写实验代码，而是通过 `adapters/` 拉起用户配置的外部 Coding Agent CLI（如 `codex` 或 `claude`），在隔离的 Worktree 中完成实验代码编写或受控工程修复；外部 Agent 退出后，由 `orchestrator/` 与 `inner_loop/protocol/` 执行确定性 `git diff` 守卫校验，只有全部通过才放行进入 GPU 调度与运行。同时支持 `manual` 模式，允许人工或交互式会话在 Worktree 中修改代码后直接触发 `rebuttal task run`。

---

## 2. L3A：Task Specification 与 Protocol Lock（`inner_loop/protocol/`）

### 2.1 规范化 Protocol Hash
- 锁定范围覆盖 `task_spec.yaml` 中所有决定实验科学含义的字段：`objective`、`hypothesis`、`code.base_commit`、`code.entrypoint`、`protocol`（数据集与版本/checksum、baselines、variables、fixed_variables、metrics、seeds）、`budget`、`acceptance_criteria`。
- 将上述字段做键排序与规范化序列化（Canonical JSON）后计算 `sha256`，写入 `protocol_hash`。

### 2.2 协议锁定与敏感路径守卫
协议一旦进入 `protocol_locked` 状态：

- **允许有限自动修复的工程问题**：语法错误、缺失非核心依赖、明显文件路径拼写错误、日志解析脚本错误等**不改变实验语义**的 Bug。
- **严禁 Agent 静默修改的内容**：实验假设、数据集划分、Baseline 定义、核心模型 forward/loss/optimizer、关键超参数、评价指标、随机种子计划、统计分析方案。
- **敏感路径检查（Sensitive Path Guard）**：每次运行前与自动修复后，Controller 检查 Worktree 的 `git diff --name-only`：
  1. 若触及 `allowed_edit_paths` 之外的文件 → **立即阻断**。
  2. 若触及 `config.yaml` 中定义的 `sensitive_paths` → **停止执行，保存 diff 与失败记录，状态转入 `needs_human_review`**。
- **协议变更流程**：如需改变实验语义（包括因 OOM 不得不调整 `batch_size`），必须：
  1. 保留旧协议及历史 Run 记录。
  2. 创建 `protocol_version + 1` 的新协议草案，记录修改原因与预期影响至 `tasks/<task_id>/changelog.md`。
  3. 经过人工审批后重新计算 `protocol_hash`，后续 Run 绑定新 Hash。

---

## 3. L3B：Git Worktree 与运行隔离（`inner_loop/isolation/`）

Git Worktree 仅解决代码目录隔离，完整运行隔离由以下 4 层共同保证：

1. **代码隔离**：每个 Task 创建独立 Worktree（如 `.rebuttal_worktrees/<task_id>`）与专属分支，严禁多个 Task 写入同一工作目录或污染主仓库工作区。
2. **输出隔离**：每个 Run 在 `.rebuttal/runs/<run_id>/` 下拥有唯一输出目录，通过环境变量或命令行参数注入输出路径，防止结果覆盖。
3. **环境快照**：复用项目既有 venv/conda 或为 Task 创建独立 venv；每次 Run 启动前采集 `python --version`、`pip freeze` 关键包版本、CUDA 与驱动版本，写入 `manifest.json`。
4. **临时资源与进程隔离**：为每个 Run 分配独立临时目录（`TMPDIR`）和进程组（`start_new_session=True`），确保超时或取消时可向整个进程组（`os.killpg`）发送信号，杜绝僵尸子进程残留。

---

## 4. L3C：本地 Task Queue 与 GPU Scheduler（`inner_loop/scheduler/`）

v1 采用单机本地队列 + 文件锁，不做分布式调度。**严禁由 Agent 自行判断 GPU 空闲并直接拉起训练进程**，一切资源分配必须经过 Scheduler。

### 4.1 GPU 资源发现与锁机制
- **资源探测**：定时调用 `nvidia-smi --query-gpu=index,name,memory.total,memory.used,memory.free,utilization.gpu --format=csv,noheader,nounits` 解析本地设备状态（通过抽象接口支持测试环境 Mock）。
- **GPU 锁**：为每张物理 GPU 维护独立锁文件（`.rebuttal/state/gpu_<id>.lock`）及租约元信息（`run_id`、`pid`、`acquired_at`）。
- **准入检查**：
  1. GPU 未被其他活跃 Run 锁定。
  2. 剩余显存满足 `task.budget.max_gpu_memory_gb` 与系统安全余量。
  3. 当前 Task 累计消耗未超出 `max_gpu_hours`。
- **孤儿锁清理（Crash Recovery）**：若锁文件中记录的 `pid` 已不存在（进程异常崩溃），Scheduler 经校验后可安全回收 GPU 锁并记录审计事件。

### 4.2 Runner 监控、OOM 与重试策略（`inner_loop/runner/`）
- **子进程执行**：通过 `subprocess.Popen` 启动，实时流式重定向 `stdout.log` 与 `stderr.log`。
- **异常识别**：
  - 超过 `max_wall_time_minutes` → 发送 `SIGTERM`，宽限期后 `SIGKILL` 整个进程组，Run 标记为 `timed_out`。
  - 匹配 CUDA OOM 特征（如 `CUDA out of memory`、`OutOfMemoryError`）→ 标记失败原因为 `oom`；仅在协议预先声明的安全策略内允许重新申请更大显存 GPU，**禁止私自修改 `batch_size` 等实验变量**。
- **有限重试与自动修复边界**：
  - 仅在 `retry_count < budget.max_retries` 且为可识别工程错误时允许触发修复重试。
  - 每次修复必须记录修复前后 `git diff`、原因、是否触及敏感路径及新 commit hash。
  - 证据校验只允许同任务、同协议的成功重跑替代工程失败。修复派发必须出现在审计日志中，与归档清单一致，并完整发生在失败结束与重跑开始之间；失败运行及负面观测仍保留。
  - 连续失败或出现逻辑错误 → 立即进入 `needs_human_review`，停止消耗算力。
  - **指标异常不重试**：运行正常结束但指标不理想时，保留原始结果，**严禁以「指标不好」为由自动重跑刷分或删除记录**。

### 4.3 Morning Digest（`inner_loop/digest/`）
针对「Sleep-Mode」夜间批跑场景，生成 `.rebuttal/reports/morning_digest.md`，汇总：
- 已完成 / 失败 / 超时 / 待人工审批的 Task 与 Run 列表。
- 消耗的 GPU-hours 与预算余额。
- 新增生成的 Evidence 摘要与异常告警（含负面结果提示）。

---

## 5. L4：Evidence Management（`inner_loop/evidence/`）

Evidence 层是内环与外环之间的质量闸门，核心设计是严格分离三个判断：

1. **Execution Validity**（`Run.status == succeeded`）：命令是否无报错跑完？
2. **Evidence Validity**（`Evidence.validation_status == validated`）：版本、对照、条件、种子与统计是否可信？
3. **Claim Support**（`Claim` 映射与人工确认）：结果是否支持目标 Claim，支持到什么程度？

### 5.1 确定性验证清单（Evidence Validation Rules）
对一组关联 `source_run_ids` 执行验证，任一必检项失败则状态置为 `rejected` 并记录原因：
1. **协议一致性**：所有 Run 的 `protocol_hash` 必须完全一致且与当前 Task 锁定协议匹配。
2. **可复现元数据完整**：`git_commit`、`dataset_checksum`、`config_checksum`、`seed` 均已记录。
3. **条件覆盖完整**：协议要求的全部 `baselines`、`variables` 组合与 `seeds` 均存在对应记录，无缺失指标或 `NaN/Inf`。
4. **对照公平性**：同一组对比实验的硬件型号、数值精度（`precision`）与固定变量（`fixed_variables`）一致，无未披露的协议偏离。
5. **无选择性报告**：同协议下的失败或负面 Run 必须在验证报告中可见，禁止过滤掉不利种子后再汇总。

### 5.2 统计汇总与产物生成
- 计算与实验设计匹配的描述性统计（如 `mean`、`std`、`median`、`n`），**禁止自动遍历多种统计检验以寻找显著性（p-hacking）**。
- 自动产出：
  - `evidence/<id>/evidence.json`（结构化汇总）
  - `evidence/<id>/interpretation.md`（Agent 解释，明确区分事实数据与解读）
  - `.rebuttal/results/tables/<name>.md` 与 `.tex`（LaTeX `booktabs` 格式表格）
- 更新 `.rebuttal/claims/claims.json` 与 `claim_map.md`（MVP 阶段由 Agent 提议映射关系、人类确认，同时支持登记「支持证据」与「矛盾/限制证据」）。
