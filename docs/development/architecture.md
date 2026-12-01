# v0.3 架构

本机 Python 是持久状态的唯一写入者。外部 Coding Agent 通过 CLI / MCP 读写结构化资料，不是嵌入式运行时。

- `models/`：七个领域模块，纯 Pydantic v2 契约。
- `state/`：锁、原子 I/O、顺序事件与单快照投影。回放不联网、不执行 Agent。
- `controller/`：Project 串行提交，派生简报、ROI、联动更新、反馈和盲测上下文。跨层传入纯渲染函数，无反向导入。
- `outer_loop/`：原文导入、只读文献查询、模板、预览、终检与本地导出。
- `adapters/`：标准库隔离子进程，只返回结构化建议。`orchestrator/` 组合十个工具和可选盲测，不自主调度实验。
- `cli/`、`mcp/`：Typer、stdio JSON-RPC 与本机 HTTP。同一控制器；界面没有私有状态数据库。

历史实验调度、论文编译和 Publisher 不在当前依赖图内。详见 [v0.3](../design/lightweight-agent-exoskeleton-v0.3.md)。
