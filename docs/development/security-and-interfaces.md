# 接口与隔离

CLI 主帮助十项，相关批注/盲测命令仍可直接调用；MCP stdio 精确十个工具，列表见 [CLI 指南](../cli-guide.md)。无 OpenReview 写权限或发布接口。

- 仅配置的项目内 PDF 可从 /api/frozen-pdf 读取。HTTP 绑定 127.0.0.1；严格 Host、Origin、写入 Content-Type、体积限制及 CSP。未经显式 opt-in 不接受 Agent 提议操作。
- 默认划词产生结构化反馈；可选桥接只传片段和作者指令，在隔离目录运行本机 CLI。建议与接受不同步，接受时检查草稿版本和锁定事实。MCP 客户端可用 `get_context(kind="draft", id=...)` 读取版本，并把它作为 `save_draft` 的 `expected_version`。如果另一会话或指标同步已更新回复，重新读取草稿后再修改。只允许预定义操作，不提供任意文件或命令接口。
- 导师 HTML 完全自包含，Markdown 不允许原始 HTML、外链资源。批注 ID 冲突拒绝写入；重复导入不撤销已处理状态。
- Reviewer 盲测白名单：冻结 PDF 路径、本人的原话、common 与本人当前回复；AC 只拿所有原话与当前回复。CLI 模式仅在支持的 macOS 沙箱和独立鉴权可用时工作；默认只准备包。
- Recon 仅向预定义公开元数据端点发只读请求，不访问审稿原文中任意 URL。离线模式不发请求。不应把启用公开检索或显式运行本机 Agent 当作默认许可。
