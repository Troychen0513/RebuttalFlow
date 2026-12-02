# v0.3 架构

本机 Python 是持久状态的唯一写入者。外部 Coding Agent 通过 CLI / MCP 读写结构化资料，不是嵌入式运行时。

- `models/`：七个领域模块，纯 Pydantic v2 契约。
- `state/`：锁、原子 I/O、顺序事件与单快照投影。回放不联网、不执行 Agent。
- `controller/`：Project 串行提交，派生简报、ROI、联动更新、反馈和盲测上下文。跨层传入纯渲染函数，无反向导入。
- `outer_loop/`：原文导入、只读文献查询、模板、预览、终检与本地导出。标题仅大小写或空白不同时合为一次查询，并保留所有关联问题和评审。
- `adapters/`：标准库隔离子进程，只返回结构化建议。`orchestrator/` 组合十个工具和可选盲测，不自主调度实验。
- `cli/`、`mcp/`：Typer、stdio JSON-RPC 与本机 HTTP。同一控制器；界面没有私有状态数据库。

`brief --reviewer R1` 由同一投影生成当前评审与公共回复的简报，保留相应的问题、指标、参考文献和开放反馈，供下一次 Agent 会话接续。

历史实验调度、论文编译和 Publisher 不在当前依赖图内。详见 [v0.3](../design/lightweight-agent-exoskeleton-v0.3.md)。

## 4. Python 工程目录结构规范

`website/` 保持独立：展示站与兼容入口可以读取公共接口，Python 核心不反向导入网站代码。下述目录树与实际包由架构测试核对，省略 `__init__.py`。

```text
RebuttalFlow/
└── src/
    └── rebuttalflow/
        ├── adapters/
        │   ├── claude_json.py
        │   ├── codex_json.py
        │   └── process.py
        ├── cli/
        │   ├── inspector.py
        │   ├── inspector_assets/
        │   ├── main.py
        │   ├── onboarding.py
        │   └── resources/
        │       └── SKILL.md
        ├── controller/
        │   ├── battle_map.py
        │   ├── brief.py
        │   ├── feedback.py
        │   ├── metrics.py
        │   ├── project.py
        │   └── redteam.py
        ├── mcp/
        │   └── server.py
        ├── models/
        │   ├── feedback.py
        │   ├── issue.py
        │   ├── metric.py
        │   ├── recon.py
        │   ├── response.py
        │   ├── review.py
        │   └── workspace.py
        ├── orchestrator/
        │   ├── blind.py
        │   └── native.py
        ├── outer_loop/
        │   ├── drafting/
        │   │   ├── export.py
        │   │   ├── render.py
        │   │   └── share_html.py
        │   ├── ingestion/
        │   │   ├── openreview.py
        │   │   └── text.py
        │   ├── linters/
        │   │   ├── anonymity.py
        │   │   ├── consistency.py
        │   │   ├── openreview_syntax.py
        │   │   └── squeezer.py
        │   └── recon/
        │       ├── extractor.py
        │       ├── fetcher.py
        │       └── store.py
        └── state/
            ├── atomic_io.py
            ├── errors.py
            ├── event_log.py
            ├── impact.py
            ├── locking.py
            ├── machines.py
            ├── projection.py
            ├── snapshot.py
            ├── staleness.py
            └── workspace.py
```
