# 本地 CLI 与 MCP

在项目目录内运行，或把 `--project-dir DIR` 放在命令之前。必须用新的项目目录初始化；旧版 `.rebuttal/` 只读保留，不会自动迁移。

`rebuttal init notes.json` 可读取本地 OpenReview API v2 的 `{"notes":[...]}`。也支持单个 Note、Python SDK `to_json()` 转出的 Note 列表，以及通过 `details="replies"` 保存的单篇投稿。一个工作区对应一篇论文。导入会从当前官方评审里提取正文、摘要、优缺点、问题和局限等常见字段，保留字段中的原话及匿名评审标识。缺少匿名标识时使用评审 note ID。后续讨论和决定留在原始文件里。自定义表单可先转换为包含 `reviewer_id` 与 `raw_text` 的本地 JSON。[OpenReview Note 格式](https://docs.openreview.net/reference/api-v2/entities/note/fields) · [官方 Python 客户端示例](https://github.com/openreview/openreview-py/blob/master/examples.md)

| 命令 | 输入与结果 |
| --- | --- |
| `init [reviews.md] --pdf paper.pdf --venue iclr` | Markdown / JSON 原文快照、项目内只读 PDF 登记、可编辑的配置。五分制可加 `--rating-scale 5`；默认十分制。 |
| `setup codex\|claude\|cursor [--write]` | 预览或安装项目级 MCP 和 Thin Skill；不覆盖已有不同配置。 |
| `brief [--json] [--reviewer R1]` | 六块跨会话简报。 |
| `map [--json]` | 按杠杆、问题严重度、共享审稿人数与成本排序。 |
| `recon add TITLE --issue R1-W1`，`run [--offline] [--submission-date YYYY-MM-DD]`，`list` | 离线准备或只读探测；缓存元数据、来源与未知项。 |
| `metric bind M1 results.csv --issue R1-W1`，`sync`，`list` | 绑定并更新 CSV/JSON 数字与表格；检查报告包含旧值、新值和需要重新审阅的回复。 |
| `check [--target R1] [--json]` | 有阻断项则非零退出。按审稿人/公共预算计数，统一换行为 LF 后按 UTF-16 计算。 |
| `export [--out NEW_DIR] [--format openreview\|one-page-tex]` | 只有终检无阻断项才导出。默认逐封 Markdown + 字符摘要；TeX 不自动编译。 |
| `ui [--port 0] [--enable-agent-bridge]` | 三栏 loopback 审阅。默认划词只入队；启用桥接还需配置 `default_agent`，生成建议后须手工接受。 |
| `share [--out review-pack.html]` | 离线批注与盲测组入口；用 `feedback import advisor-comments.json`、`feedback list`、`feedback resolve ID`、`redteam prepare --persona R1` 或显式 `redteam run --persona ac --agent claude`。 |

隐藏维护入口：`state rebuild` 依据日志恢复派生文件；`mcp serve` 是 MCP 的 stdio 入口。`squeeze-check R1 --candidate short.md` 只验证候选稿，不修改草稿。

**MCP。** 十个工具：`rebuttal_brief`、`get_context`、`upsert_issues`、`get_battle_map`、`recon_references`、`bind_metric`、`sync_metrics`、`save_draft`、`check_preflight`、`manage_feedback`。参数与枚举通过 `tools/list` 发现。读取单个实体用 `get_context(kind, id)`；压字用 `check_preflight(target, candidate_text)`；红队和批注通过 `manage_feedback(action, data)`。

**数据例子。** CSV 首行 `model,acc`，数据行 `ours,78.4`；模板 `Accuracy: {{metric:M1.ours_acc:.1f}}%`。JSON 支持扁平对象，也支持 `{"rows":[{"model":"ours","acc":78.4}],"scalars":{"score":78.4},"claim_direction":"supports"}`。一个源文件的哈希变化会重绘所有绑定稿。方向改变或指标相对变化至少 5% 时，复核原始数据与措辞后再次调用 `save_draft`（保留未指定的锁定片段和 Issue 映射）。

**隐私。** `recon run` 在线模式将候选查询发送给公开服务；不希望联网请加 `--offline`。CLI 盲测是可选项，当前需可用的 macOS 沙箱、对应本机 CLI 及独立授权。默认 prepare、批注和导出不调用模型。
