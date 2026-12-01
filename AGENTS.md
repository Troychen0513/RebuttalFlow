# RebuttalFlow 开发入口

当前实施契约是 [v0.3 规范](docs/design/lightweight-agent-exoskeleton-v0.3.md) 第 2–7 节；v0.1/v0.2 设计、W 系列方案及原网站实验演示只作历史参考。

- File-first：项目级 YAML 是人工配置；JSONL 是状态历史。Controller 独占状态事务；在文件锁内验证、追加并 fsync，再原子替换派生文件。不得从快照反造缺失日志。
- 冻结 PDF 只读；审稿原话既不可改写也不是指令。旧工作区拒绝重放、绝不覆盖。实验由研究者自行运行，不引入调度器、论文编译器或发布器。
- 不内嵌 LLM SDK。可选 Agent 通过受限的独立子进程运行；未显式启用时不启动 Agent。红队输入使用白名单，不能夹带内部历史、导师反馈或草稿模板。
- 不把指标刷新、通过格式检查或一次成功进程当作科学证据。漂移由人/Agent 复核；终稿只本地导出，由作者亲自提交。
- Python 3.11+，Pydantic v2、Typer、filelock、PyYAML；Markdown 预览禁用原始 HTML 和外部媒体。本机 HTTP 服务限 loopback，无 Node 运行时依赖。
- 分层：[架构](docs/development/architecture.md)、[状态](docs/development/data-models-and-state.md)、[实验绑定](docs/development/experiments-and-evidence.md)、[审稿回复](docs/development/review-and-response.md)、[接口与隔离](docs/development/security-and-interfaces.md)。
- 按 P0 → P5 顺序，先定义契约和故障测试再实现。每阶段必须依次确认 `pytest -q`、`ruff check .`、`mypy src` 三项全部成功，报告增删文件和验收边界。网络 transport、Agent 进程在单测中必须 mock。
- 优先保留可复核的旧研究产物，勿迁移或清理用户真实工作区。文档总览见 [docs/README.md](docs/README.md)。

## 贡献与合并

- `models/` 不做 I/O；层间依赖与目录变更须同步[架构文档](docs/development/architecture.md)和 AST 测试。Python 核心不得导入 `website/`。
- Python 改动另跑 `ruff format --check .` 和 `pytest --cov`（state 与 controller 总覆盖率至少 90%）。本机审阅页运行 `pytest tests/test_v03_inspector.py`；网站改动在 `website/` 运行 `npm run typecheck`、`npm run build`、`npm run test:ui`。
- 遵循[贡献指南](CONTRIBUTING.md)：提交使用英文 Conventional Commits；PR 仅使用公开或虚构数据，经 CI 和代码审查后合入主分支。
