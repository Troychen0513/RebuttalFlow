# RebuttalFlow

[English](README.md) · [CLI 指南](docs/cli-guide.md) · [v0.3 规范](docs/design/lightweight-agent-exoskeleton-v0.3.md)

给作者和 Coding Agent 共用的本地 Rebuttal 工作区。冻结 PDF、审稿原话、实验数字和回复模板各有明确来源；跨会话用一份短简报恢复进度，不依赖聊天历史。

## 先试一次，不用准备论文

在仓库根目录运行以下命令（需要 Python 3.11+ 和 `uv`）。不需要 OpenReview 账号或模型密钥。打开终端打印的本机地址，点 R1，就能看到回复和绑定的实验表格。

```sh
uv tool install --from . rebuttalflow
demo=$(mktemp -d)
uv run --no-project --with . python examples/lightweight_workspace_demo/run.py --output "$demo"
rebuttal --project-dir "$demo" ui
```

## 换成自己的论文

在新的论文目录中放入 `reviews.md`，用 `# R1`、`# R2` 区分审稿人。然后运行：

```sh
rebuttal init reviews.md
rebuttal setup codex --write
rebuttal brief
```

看到简报列出审稿人，就说明导入成功。Claude Code 用户把 `codex` 换成 `claude`。在客户端确认信任论文目录，并按提示授权本地 MCP 工具。

Markdown 用 `# R1`、`# Reviewer 2` 分段；也支持含 `reviewer_id` 与 `raw_text` 的 JSON。会议预设只是可调整的起始字符预算，请按当届官方要求修改 `.rebuttal/config.yaml`。

1. MCP 拆解审稿原话，记录 PDF 锚点、跨审稿人共性和我方口径。用 `rebuttal map` 排序，用 `rebuttal recon run --offline` 离线提取点名文献。
2. 自行运行实验。绑定 CSV/JSON 后，在草稿里用 `{{metric:M1.ours_acc:.2f}}` 或 `{{table:M1}}`。源数据变化后执行 `metric sync`，所有关联回复一起更新；漂移需复核措辞。
3. `check` 检查字符、语法、匿名、覆盖与跨稿一致性，不判断研究结论是否成立。`share` 导出离线导师批注页，`feedback import` 回收批注；`redteam prepare` 默认只生成盲测包。
4. `export` 只导出本地 Markdown 或 TeX 源码。没有 OpenReview 写接口、自动提交或内置 LLM SDK。

[离线示例](examples/lightweight_workspace_demo/README.md) · [开发入口](AGENTS.md)。Python 3.11+，开发安装用 `.[dev]`。旧工作区应原样保留，在新目录重新导入；v0.2 基线是 `856235a`。
