# RebuttalFlow 开发文档索引与导航

[项目使用说明](../README.md) · [开发约束](../AGENTS.md) · [原始设计与长期愿景](rebuttal_research_harness_design.md)

| 开发任务 | 专题规范 |
| --- | --- |
| 包结构、接口边界与依赖方向 | [01 总体架构](01_architecture.md) |
| 状态机、文件格式与恢复 | [02 数据模型与状态](02_data_models_and_state.md) |
| 审稿、问题分流、回复与审计 | [03 外环](03_outer_loop_review_and_response.md) |
| 实验协议、隔离执行与证据 | [04 内环](04_inner_loop_experiment_and_evidence.md) |
| 人工审批、凭据隔离与发布 | [05 安全与接口](05_security_hitl_and_interfaces.md) |
| 测试策略、故障注入与验收 | [06 验证与测试](06_verification_and_testing.md) |
| 各阶段范围与里程碑 | [07 实施路线图](07_implementation_roadmap.md) |
| 双语展示站、沙盒与本地桥接 | [08 网站规范](08_project_website.md)；[构建与部署](../website/README.md) |

## 文档维护规范

1. **单一事实来源（SSOT）**：每个 Schema、状态机或 CLI 契约只在归属文档中定义一次，其他文档通过链接引用，不复制粘贴。
2. **变更同步原则**：
   - 任何涉及实体字段或状态转移的修改，必须先更新 `02_data_models_and_state.md`。
   - 任何涉及新 CLI 命令或权限边界的修改，必须先更新 `05_security_hitl_and_interfaces.md`。
   - 任何新增的架构约束或故障场景，必须同步补充到 `06_verification_and_testing.md` 的检查项中。
3. **版本演进**：原始设计用作历史基线；重大接口调整应同步更新对应专题规范与验收用例。
