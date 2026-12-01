# RebuttalFlow 文档

## 使用项目

- [CLI 指南](cli-guide.md)：运行演练、导入材料、核对已有证据与使用 OpenReview。
- [交互工作台](../website/README.md)：构建双语沙盒、运行浏览器测试与发布 GitHub Pages。
- [可复核的证据审计案例](../examples/public_evidence_audit/README.md)：样例输入、预期判定与复跑命令。

## 本地开发

先读 [AGENTS.md](../AGENTS.md) 了解开发约束。从仓库根目录安装开发依赖并运行检查：

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
pytest -q
ruff check .
mypy src
```

## 下一阶段改进（Integrated Rebuttal Workspace）

项目正在向「统一接口平面的一体化 Rebuttal 集成工作空间」演进，相关设计与分阶段改造规范位于：

- [v0.2 产品与工程规划](design/integrated-rebuttal-workspace-v0.2.md)：Integrated Rebuttal Workspace 的产品定位、信息架构与 W0–W7 路线图。
- [项目改进总纲](improvement/README.md)：基于现状代码的差距审计、统一接口架构与阶段进度追踪。
  - [W1：项目中心数据模型、实体关系与失效规则](improvement/w1-domain-and-state.md)
  - [W2：一体化工作流引擎与统一接口平面（CLI / MCP / Thin Skill）](improvement/w2-workflow-and-interfaces.md)
  - [Adaptive Loop：动态研究反馈与策略调整闭环](improvement/adaptive-feedback-loop.md)
  - [W3：持久化集成工作台 UI、端到端演示与评测体系](improvement/w3-workspace-ui-and-eval.md)

## 开发规范

`development/` 按开发任务组织当前契约和验收标准。`design/` 保存[v0.1 原始系统设计](design/research-harness-v0.1.md)与[v0.2 集成工作空间规划](design/integrated-rebuttal-workspace-v0.2.md)，用于了解演进背景与目标愿景，不直接替代当前实现契约。

| 开发任务 | 专题规范 |
| --- | --- |
| 包结构、接口边界与依赖方向 | [系统架构](development/architecture.md) |
| 状态机、文件格式与恢复 | [数据模型与状态](development/data-models-and-state.md) |
| 审稿、问题分流、回复与审计 | [审稿与回复外环](development/review-and-response.md) |
| 实验协议、隔离执行与证据 | [实验与证据内环](development/experiments-and-evidence.md) |
| 人工审批、凭据隔离与发布 | [安全与接口](development/security-and-interfaces.md) |
| 测试策略、故障注入与验收 | [工程验证](development/verification-and-testing.md) |
| 各阶段设计范围与验收标准 | [实施路线图](development/implementation-roadmap.md) |
| 双语展示站、沙盒与本地桥接 | [网站规范](development/website.md) |
| Excalidraw 风格科研项目主页方案与开发提示词 | [Project Page 方案](project-page/README.md) · [Prompt](project-page/prompt.md) |

## 文档维护规范

1. **单一事实来源（SSOT）**：每个 Schema、状态机或 CLI 契约只在归属文档中定义一次，其他文档通过链接引用，不复制粘贴。
2. **变更同步**：先更新字段、状态或接口的归属规范；新增架构约束或故障场景时，同时补充[工程验证](development/verification-and-testing.md)的检查项。
3. **版本演进**：原始设计用作历史基线；重大接口调整应同步更新对应专题规范与验收用例。
