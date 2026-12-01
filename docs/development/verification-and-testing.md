# v0.3 验证

每个阶段运行 `pytest -q`、`ruff check .`、`mypy src`（strict）。开发覆盖率检查：`pytest -q --cov`，门槛为 state 与 controller 合计 90%。禁止用测试向公网发探测、调用真实 Agent 或提交任何内容。

- 内核：锁冲突、并发更新、旧 schema 拒绝、日志损坏、事件后崩溃、从日志幂等重建。
- 领域：六块简报预算、ROI、活数字/方向漂移、多草稿同步、字符与锁定片段、匿名/语法/覆盖；网络通过注入 transport 测试。
- 接口：stdio 工具契约、本机 loopback HTTP 正反例、可选桥接显式开启/接受、隔离盲测白名单。
- 全流程：`tests/test_v03_e2e_rebuttal_week.py`。浏览器用 `website/tests/inspector.mjs` 验证桌面/移动、离线 HTML 选择批注、实际 JSON 下载与 CLI 回流。

这些验证不证明任何外部服务当前可访问，不验证真实账号、模型输出质量或学术结论。
