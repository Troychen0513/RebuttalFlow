# RebuttalFlow 开发文档索引与导航

本目录将原始设计稿 [rebuttal_research_harness_design.md](../rebuttal_research_harness_design.md) 按照 **Python Harness 工程化开发流程** 拆分为 7 份职责单一、可直接指导研发与验收的规范文档。

---

## 1. 文档全景与拆分逻辑

```text
RebuttalFlow/
├── rebuttal_research_harness_design.md   # 原始总体设计基线（愿景与原则）
├── AGENTS.md                             # Harness 开发总入口（红线、不变量与地图）
└── docs/
    ├── README.md                                  # 本文件：文档导航与维护规范
    ├── 01_architecture.md                         # 架构与 Python 包设计（骨架与依赖边界）
    ├── 02_data_models_and_state.md                # 数据模型、状态机与 File-First 存储引擎
    ├── 03_outer_loop_review_and_response.md       # 外环：Review Ingestion / Triage / Response / Audit
    ├── 04_inner_loop_experiment_and_evidence.md   # 内环：Task Spec / Protocol Lock / GPU Scheduler / Evidence
    ├── 05_security_hitl_and_interfaces.md         # 安全模型 / HITL 审批 / Publisher / CLI & MCP 接口
    ├── 06_verification_and_testing.md             # 测试策略 / 故障注入 / 端到端验收 / CI 门禁
    └── 07_implementation_roadmap.md               # Phase 0–6 里程碑规划与 Backlog 拆解
```

### 为什么这样拆分？

- **按控制流与数据流解耦**：把「状态内核（02）」「外环审稿与写作（03）」「内环实验与证据（04）」「安全边界与对外接口（05）」拆开，确保每个文档都能独立对应一组 Python 子包与独立的验收闭环。
- **适应 Agent 辅助开发（Harness Engineering）**：开发过程中，Coding Agent 只需加载 `AGENTS.md` + 当前任务对应的 1–2 份专题文档，避免单文档过长导致上下文稀释或规则遗漏。
- **支持分阶段交付**：`07_implementation_roadmap.md` 将上述规格映射到 Phase 0–6，确保 v1 聚焦可落地的本地 Rebuttal 工具，同时为 Phase 5（主动科研诊断）和 Phase 6（通用 Research Harness）保留扩展接口。

---

## 2. 推荐阅读路径

### 路径 A：架构师 / 项目负责人（全局评审）
1. [AGENTS.md](../AGENTS.md)
2. [01_architecture.md](./01_architecture.md)
3. [02_data_models_and_state.md](./02_data_models_and_state.md)
4. [05_security_hitl_and_interfaces.md](./05_security_hitl_and_interfaces.md)
5. [07_implementation_roadmap.md](./07_implementation_roadmap.md)

### 路径 B：Phase 0 状态内核开发者
1. [AGENTS.md](../AGENTS.md)
2. [01_architecture.md](./01_architecture.md)
3. [02_data_models_and_state.md](./02_data_models_and_state.md)
4. [06_verification_and_testing.md](./06_verification_and_testing.md)（重点看单元测试与存储故障注入）

### 路径 C：外环模块开发者（Review / Triage / Draft / Audit）
1. [02_data_models_and_state.md](./02_data_models_and_state.md)（Issue / Claim / ResponseBlock）
2. [03_outer_loop_review_and_response.md](./03_outer_loop_review_and_response.md)
3. [05_security_hitl_and_interfaces.md](./05_security_hitl_and_interfaces.md)（外部输入安全与 CLI 契约）

### 路径 D：内环模块开发者（Experiment Engine / GPU / Evidence）
1. [02_data_models_and_state.md](./02_data_models_and_state.md)（Task / Run / Evidence）
2. [04_inner_loop_experiment_and_evidence.md](./04_inner_loop_experiment_and_evidence.md)
3. [06_verification_and_testing.md](./06_verification_and_testing.md)（Toy Experiment 集成测试与故障注入）

---

## 3. 文档维护规范

1. **单一事实来源（SSOT）**：每个 Schema、状态机或 CLI 契约只在归属文档中定义一次，其他文档通过链接引用，不复制粘贴。
2. **变更同步原则**：
   - 任何涉及实体字段或状态转移的修改，必须先更新 `02_data_models_and_state.md`。
   - 任何涉及新 CLI 命令或权限边界的修改，必须先更新 `05_security_hitl_and_interfaces.md`。
   - 任何新增的架构约束或故障场景，必须同步补充到 `06_verification_and_testing.md` 的检查项中。
3. **版本演进**：当前整套文档对应 **v0.1 设计定稿阶段**；进入 Phase 0 编码后，如发生重大接口调整，应在文档顶部更新版本号与变更摘要。
