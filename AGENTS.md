# RebuttalFlow Harness 开发入口指南（AGENTS.md）

> **用途：** 本文件是人类开发者与 Coding Agent 参与 RebuttalFlow（Python）开发的统一入口。它遵循 **Harness Engineering** 的渐进式披露原则：这里只保留全局不变量、架构红线、开发纪律与文档地图；详细设计请按需查阅 `docs/` 目录下的专题规范。

---

## 1. 项目定位与核心原则

**RebuttalFlow = An External Research Workflow Orchestration Framework** —— 一个独立于 Claude Code、Codex 等现有 Coding Agent 的 **File-First、可审计、Human-in-the-Loop（HITL）外部科研工作流编排框架**。

- **它不是**一个新的 Coding Agent（严禁内嵌 LLM SDK 或重造对话/工具循环）。
- **它也不是**一个松散的 Skill / Prompt 集合（不依赖 Agent 自觉遵守口头约束）。
- **它是**一个能够组织、调度、约束和管理现有 Coding Agent（通过可插拔的外部 Agent Adapter）完成科研工作流的确定性外部编排系统：以学术论文 Rebuttal 为首个落地场景（阶段 A），逐步演进为主动科研诊断（阶段 B）与通用 Research Harness（阶段 C）。

开发全过程必须遵守以下 **8 条不可违背的架构不变量（Golden Invariants）**：

1. **File-First 事实源**：Markdown / JSON / JSONL / YAML / Git commit 与实验产物是一等公民，不引入不可读的中心数据库作为唯一事实源。
2. **编排与认知分离（Agent-Agnostic Orchestration）**：RebuttalFlow 负责工作流编排、上下文打包、拉起并管理外部 Coding Agent（Claude Code / Codex 等）、以及对产出做确定性校验；Python `Controller` 独占所有核心状态转移、文件锁、预算检查与原子写入。
3. **不内嵌 Agent 运行时**：禁止在 `rebuttalflow` 中引入 `openai` / `anthropic` / `langchain` / `crewai` 等 LLM SDK；外部 Agent 一律视为可替换、不可信的子进程 Worker。
4. **只追加审计日志**：`.rebuttal/state/events.jsonl` 只允许追加（append-only），禁止原地修改；任何状态快照损坏都必须支持从事件日志重建。
5. **实验记录不可变**：每个 `Run` 独立归档，严禁覆盖历史运行结果，严禁静默丢弃失败或负面实验结果。
6. **Protocol Lock 不可静默绕过**：实验协议锁定后，任何影响实验语义的改动必须走新版本协议与人工审查流程。
7. **三层判断严格解耦**：`Execution Validity`（跑通）≠ `Evidence Validity`（可信）≠ `Claim Support`（证实），模型和代码不得混为一谈。
8. **最小权限与发布隔离**：外部 Coding Agent 子进程环境严禁持有 OpenReview 写入凭证或宿主敏感环境变量；正式发布只能通过独立 `Publisher` 在校验一次性内容 Hash 审批后执行。

---

## 2. 技术栈红线（v1 阶段）

- **语言**：Python 3.11+
- **CLI**：Typer（先 CLI，后 MCP Adapter，业务逻辑下沉到 Python Library）
- **数据模型与校验**：Pydantic v2
- **文件锁与并发**：`filelock` + 临时文件写入 + `fsync` + `os.replace` 原子替换
- **隔离与执行**：Git Worktree + `subprocess` + `nvidia-smi` 本地监控
- **论文构建**：LaTeX + Git + `latexmk` / `latexdiff`
- **质量与测试**：`pytest`、`ruff`、`mypy`
- **明确禁止（v1 不得过早引入）**：Redis、Kafka、Kubernetes、重型 ORM/数据库、复杂多 Agent 自主编排框架、重型全栈 Web 后端或将核心状态迁入前端运行时。
- **展示与本地桥接边界（`website/`）**：`website/` 为独立于核心 Python 包的双语静态演示站与可选本机回环桥接层（`website/bridge/`，仅绑定 `127.0.0.1`、不落盘凭证、不暴露 `submit --live`）。`src/rebuttalflow/` 禁止反向依赖 `website/`。

### 工作区与唯一事实源契约（Single Source of Truth）

- **业务状态事实源**：`.rebuttal/state/events.jsonl` 为唯一持久化状态事实源；`state/*.json` 快照与 `deliverables/` 均为可重建或受控派生产物。
- **架构依赖事实源**：`tests/unit/test_architecture_layers.py` 中的 AST 规则为 Layer 0–5 依赖边界的唯一可执行权威；`docs/development/architecture.md` 的目录树必须通过单测与实际源码保持同步。
- **配置与模型事实源**：`src/rebuttalflow/models/` 下的 Pydantic v2 Schema（`extra="forbid"`）为 CLI 与外部提案的唯一数据结构契约。

### 按范围最小验证矩阵（Scoped Verification）

涉及多个范围时，执行各范围验证命令的并集。开发环境安装见 [CONTRIBUTING.md](CONTRIBUTING.md)。

| 修改范围 | 最小验证命令 |
| --- | --- |
| `src/rebuttalflow/` 或 `tests/` | `ruff check . && ruff format --check . && mypy src && pytest`；另运行 `pytest --cov --cov-report=term-missing`，确保 `state` + `controller` 覆盖率 ≥ 90% |
| `website/bridge/` | `ruff check website/bridge && PYTHONPATH=website/bridge pytest website/bridge/test_bridge.py` |
| `website/` 前端资源 | `cd website && npm run typecheck && npm run build && npm run test:ui` |

### 提交规范

按单一目的拆分提交，使用无 emoji 的英文 Conventional Commits（如 `feat(linters): ...`、`fix(adapters): ...`、`chore(ci): ...`）。关联 Issue 时在提交正文注明 `Closes #ID`。

---

## 3. 文档地图（按需阅读）

| 文档 | 主题 | 何时必读 |
| --- | --- | --- |
| [原始系统设计](docs/design/research-harness-v0.1.md) | 原始系统设计与愿景基线（v0.1） | 理解项目背景与长期演进路线（A → B → C） |
| [docs/README.md](./docs/README.md) | 文档总览、阅读顺序与维护规范 | 首次加入项目或新增/变更设计文档前 |
| [系统架构](docs/development/architecture.md) | 总体架构、Python 包结构与依赖分层红线 | 搭建工程骨架、新增模块、定义接口边界前 |
| [数据模型与状态](docs/development/data-models-and-state.md) | `.rebuttal/` 工作区、Pydantic Schema、状态机与存储协议 | 开发 Phase 0 状态内核、修改任何实体字段前 |
| [审稿与回复外环](docs/development/review-and-response.md) | 外环模块：Review 拉取、Triage、论文修改、回复与 Linter | 开发 Phase 1 / Phase 3 / Phase 4 外环功能前 |
| [实验与证据内环](docs/development/experiments-and-evidence.md) | 内环模块：Task Spec、Protocol Lock、Worktree/GPU 调度、Evidence | 开发 Phase 2 / Phase 3 实验与证据模块前 |
| [安全与接口](docs/development/security-and-interfaces.md) | 安全威胁模型、HITL 审批、独立 Publisher、CLI 与 MCP 规范 | 开发 CLI、审批门、Publisher 或 MCP 适配层前 |
| [工程验证](docs/development/verification-and-testing.md) | Harness 开发纪律、测试金字塔、故障注入与质量门禁 | 编写测试、配置 CI、验收每个 Phase 前 |
| [实施路线图](docs/development/implementation-roadmap.md) | 各阶段的设计范围与里程碑验收标准 | 规划迭代、领取开发任务、评估交付范围时 |
| [网站规范](docs/development/website.md) | 项目对外展示网站设计、交互与验收规范（`website/`） | 设计、开发或更新项目静态展示站前 |

---

## 4. Harness 开发工作流（Spec-Driven Loop）

在进入编码阶段后，每个功能模块的开发都遵循固定闭环：

1. **先查规范**：阅读对应专题文档中的 Schema、状态转移和验收标准；如发现设计缺口，先更新文档再动代码。
2. **严守分层**：遵循[系统架构](docs/development/architecture.md)定义的单向依赖 DAG，禁止跨层调用或循环导入。
3. **契约先行**：先定义 Pydantic Schema、状态转移表与 CLI/Library 接口签名，再写实现逻辑。
4. **验证驱动**：先写单元测试与故障注入测试（参考[工程验证](docs/development/verification-and-testing.md)），再让实现通过所有质量门禁。
5. **按阶段推进**：严格按[实施路线图](docs/development/implementation-roadmap.md)从 Phase 0 逐阶段交付，不并行铺开所有高阶模块。
