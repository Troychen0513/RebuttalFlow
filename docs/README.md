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

## 开发规范

`development/` 按开发任务组织当前契约和验收标准。`design/` 保存[原始系统设计](design/research-harness-v0.1.md)，用于了解背景，不作为当前实现说明。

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

## 文档维护规范

1. **单一事实来源（SSOT）**：每个 Schema、状态机或 CLI 契约只在归属文档中定义一次，其他文档通过链接引用，不复制粘贴。
2. **变更同步**：先更新字段、状态或接口的归属规范；新增架构约束或故障场景时，同时补充[工程验证](development/verification-and-testing.md)的检查项。
3. **版本演进**：原始设计用作历史基线；重大接口调整应同步更新对应专题规范与验收用例。
