# v0.3 验证

每个阶段运行 `pytest -q`、`ruff check .`、`mypy src`（strict）。开发覆盖率检查：`pytest -q --cov`，门槛为 state 与 controller 合计 90%。禁止用测试向公网发探测、调用真实 Agent 或提交任何内容。

- 内核：锁冲突、并发更新、旧 schema 拒绝、日志损坏、事件后崩溃、从日志幂等重建。
- 领域：六块简报预算、ROI、活数字/方向漂移、多草稿同步、字符与锁定片段、匿名/语法/覆盖；网络通过注入 transport 测试。
- 接口：stdio 工具契约、本机 loopback HTTP 正反例、可选桥接显式开启/接受、隔离盲测白名单。
- 全流程：`tests/test_v03_e2e_rebuttal_week.py`。浏览器用 `website/tests/inspector.mjs` 验证桌面/移动、离线 HTML 选择批注、实际 JSON 下载与 CLI 回流。
- 交付：`python -m build` 在隔离环境构建 sdist，再从 sdist 构建 wheel；干净虚拟环境只安装 wheel，使用 `python -I scripts/ci/verify_installed.py` 的绝对路径从源码目录外验证 CLI、MCP、Skill、本机审阅静态资源和离线导出。浏览器集成使用同一 wheel，不能仅靠 editable 安装证明交付完整。
- 有界失败与诊断：Python/网站任务上限 15 分钟，打包任务上限 10 分钟；浏览器操作、CLI 子进程及服务启动/退出另设局部超时。`website/tests/support.test.mjs` 验证超时与退出处理。CI 保存 JUnit、覆盖率 XML、打包日志，以及失败时的 UI 截图和 trace，保留 7 天。复现命令见 [贡献指南](../../CONTRIBUTING.md#安装包与-ci-诊断)。

这些验证不证明任何外部服务当前可访问，不验证真实账号、模型输出质量或学术结论。
