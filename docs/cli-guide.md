# 本地 CLI 与 MCP

在项目目录内运行，或把 `--project-dir DIR` 放在命令之前。必须用新的项目目录初始化；旧版 `.rebuttal/` 只读保留，不会自动迁移。

**从 Agent 开始。** 可在空目录先执行 `uvx --from /绝对路径/本地.whl rebuttalflow setup codex --write`。审阅生成的项目配置，在 Codex 中正常确认信任该目录，再启用对应 MCP 工具。安装器不替你信任目录、不取消工具审批，也不改全局设置。无人值守的 `codex exec` 在没有已授权工具策略时可能拒绝调用；进程退出 0 不能证明 MCP 成功。

`rebuttal init notes.json` 可读取本地 OpenReview API v2 的 `{"notes":[...]}`。也支持单个 Note、Python SDK `to_json()` 转出的 Note 列表，以及通过 `details="replies"` 保存的单篇投稿。一个工作区对应一篇论文。导入会从当前官方评审里提取正文、摘要、优缺点、问题和局限等常见字段，保留字段中的原话及匿名评审标识。缺少匿名标识时使用评审 note ID。后续讨论和决定留在原始文件里。自定义表单可先转换为包含 `reviewer_id` 与 `raw_text` 的本地 JSON。[OpenReview Note 格式](https://docs.openreview.net/reference/api-v2/entities/note/fields) · [官方 Python 客户端示例](https://github.com/openreview/openreview-py/blob/master/examples.md)

| 命令 | 输入与结果 |
| --- | --- |
| `init INPUT --pdf paper.pdf --venue neurips` | INPUT 可为 OpenReview forum URL、作者侧 API v2 JSON、Markdown、粘贴文本文件或 stdin (`-`)。URL 只向官方 API 发 GET，不下载 PDF；遇到 403 改用本地导出。仅显式 `--author-access` 才使用环境变量 OPENREVIEW_TOKEN，不读取浏览器凭据。 |
| `review add-followup R1 note.txt --note-id NOTE_ID` | 逐字追加追问，不改首轮快照；相同 ID 和原文重复导入无副作用，冲突拒绝。MCP 用 `get_context("discussion","R1")` 取追问；新追问之后需要重新审阅并保存该封信。 |
| `init [reviews.md] --pdf paper.pdf --venue iclr` | 导入原文并登记只读 PDF。可用 `--char-limit` 和 `--common-char-limit` 分别设置回复预算，用 `--deadline 2026-12-12T23:59:00-08:00` 记录带时区的截止时间。五分制可加 `--rating-scale 5`。 |
| `setup codex\|claude\|cursor [--write]` | 预览或安装项目级 MCP 和 Thin Skill；不覆盖已有不同配置。 |
| `brief [--json] [--reviewer R1]` | 六块跨会话简报。 |
| `map [--json]`、`map --coverage [--json]` | 前者按杠杆、问题严重度、共享审稿人数与成本排序。`--coverage` 逐条列出问题、状态和关联的非空草稿，并展示已记录的处置说明。 |
| `recon add TITLE --issue R1-W1`，`run [--offline] [--submission-date YYYY-MM-DD]`，`list` | 离线准备或只读探测；缓存元数据、来源与未知项。 |
| `metric bind M1 results.csv --issue R1-W1`，`sync`，`list` | 绑定并更新 CSV/JSON 数字与表格；检查报告包含旧值、新值和需要重新审阅的回复。 |
| `metric impact M1` | 查看 M1 的源路径、关联问题，以及使用该指标的草稿目标。只读取已经保存的工作区，源文件暂时离线时也可查询。 |
| `check [--target R1] [--json]` | 有阻断项则非零退出。按审稿人/公共预算计数，统一换行为 LF 后按 UTF-16 计算。 |
| `export [--out NEW_DIR] [--format openreview\|one-page-tex] [--target R1]` | 默认检验并导出整个工作区。可重复 `--target` 只准备指定回复。如果选定评审的问题由公共回复覆盖，把 `--target common` 一并加入。 |
| `ui [--port 0] [--enable-agent-bridge]` | 三栏 loopback 审阅。默认划词只入队；启用桥接还需配置 `default_agent`，生成建议后须手工接受。 |
| `share [--out review-pack.html] [--target R1]` | 导出供导师或合作者批注的 HTML。可重复 `--target` 只分享选择的评审和当前回复。标题显示草稿版本，批注仍用 `feedback import advisor-comments.json` 回收。 |

隐藏维护入口：`state rebuild` 依据日志恢复派生文件；`mcp serve` 是 MCP 的 stdio 入口。`squeeze-check R1 --candidate short.md` 只验证候选稿，不修改草稿。

收到旧版本的批注后，用 `rebuttal feedback list --check-anchors` 核对开放批注的摘录。`anchors` 会报告 `present`、`multiple_matches`、`not_found` 或 `draft_missing`。重复或找不到的摘录需要作者定位。处理后用 `feedback resolve ID` 记为已采纳，或加 `--status dismissed` 记为已关闭。

**MCP。** 十个工具：`rebuttal_brief`、`get_context`、`upsert_issues`、`get_battle_map`、`recon_references`、`bind_metric`、`sync_metrics`、`save_draft`、`check_preflight`、`manage_feedback`。参数与枚举通过 `tools/list` 发现。读取单个实体用 `get_context(kind, id)`；压字用 `check_preflight(target, candidate_text)`；红队和批注通过 `manage_feedback(action, data)`。

**数据例子。** CSV 首行 `model,acc`，数据行 `ours,78.4`；模板 `Accuracy: {{metric:M1.ours_acc:.1f}}%`。JSON 支持扁平对象，也支持 `{"rows":[{"model":"ours","acc":78.4}],"scalars":{"score":78.4},"claim_direction":"supports"}`。一个源文件的哈希变化会重绘所有绑定稿。方向改变或指标相对变化至少 5% 时，复核原始数据与措辞后再次调用 `save_draft`（保留未指定的锁定片段和 Issue 映射）。

**文献比较。** `recon note REF-01 TEXT` 用于记录作者已经核实的比较。更新会保存在现有参考文献卡，下一次简报将它从待比较项移出。

**隐私。** `recon run` 在线模式将候选查询发送给公开服务；不希望联网请加 `--offline`。CLI 盲测是可选项，当前需可用的 macOS 沙箱、对应本机 CLI 及独立授权。默认 prepare、批注和导出不调用模型。

**评分量表。** `--rating-scale 6 --confidence-scale 5` 表示两个各自从 1 开始的区间；评分原值不换算。普通文本默认 10 / 5；有届次标识的 NeurIPS 2026 主会官方评审可识别[当届六分制](https://neurips.cc/Conferences/2026/MainTrackHandbook)，其他 OpenReview 数值评分请声明量表。零起点、负值、反向量表、非中心的边界区或文字等级可用 `--score-config scores.yaml`（不能和简写混用）：

```yaml
rating_scale:
  min: -2
  max: 2
  higher_is_better: false
  borderline: [-0.5, 0.5]
  labels: {Accept: -2, Borderline: 0, Reject: 2, Abstain: null}
confidence_scale: {min: 0, max: 100}
```

原始字符串、数值、量表随评审快照冻结。未映射标签、越界值和冲突分母会阻止初始化，不会被当成低分；显式弃权不计分。默认翻盘区是范围中间三分之一（历史 5/10 分制保留原区间），是一种工作排序而非录用概率。带 `Official Review of Submission… by Reviewer …` 标头的网页复制文本可自动分段；请单独复制评审，勿混入决定和作者回复。

用 `rebuttal state draft-diff R1` 查看这封回复最近两版渲染正文的行级差异。可用 `--from-version 1 --to-version 3 --json` 指定版本并查看字符数。版本 `0` 代表空白草稿。数字从当时保存的正文读取，源文件后来发生变化时仍可以核对原版。
