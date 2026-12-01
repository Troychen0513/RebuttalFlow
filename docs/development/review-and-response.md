# 审稿与回复

从本地文本/Markdown 或 JSON 导入审稿原文、分数、置信度和内容哈希。PDF 只登记项目内路径，不修改。Issue 由外部 Agent 通过 upsert_issues 提交；片段必须与对应 reviewer 原文逐字匹配。

公式和表格终检按 CommonMark 识别代码块和行内代码，示例代码里的美元符号和竖线可原样展示。[OpenReview Markdown 指南](https://docs.openreview.net/how-to-guides/submissions-comments-reviews-and-decisions/how-to-add-formatting-to-reviews-or-comments)

回复 target 是 common 或已导入的 reviewer_id。MCP save_draft 写入模板和渲染稿，保留未显式替换的 issue_ids 和 locked_spans。模板支持 `{{metric:M1.key:.2f}}`、`{{table:M1}}`。生成数字、字符计数和检查结果由 Python 决定。

终检包含 UTF-16 字符、语法残留、匿名项、非 deferred 问题覆盖、陈旧数字和跨稿可识别数字冲突。语气及学术结论仍由作者审核。不编译论文；仅导出无阻断问题的 Markdown 或 TeX 骨架。导师批注可导入与闭环，红队隔离上下文不含内部草稿历史。
