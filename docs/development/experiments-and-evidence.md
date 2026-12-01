# 实验产物与活数字

实验在用户自己的环境运行。RebuttalFlow 不启动实验、不管理 GPU，不自动解释因果或科学支持度。

`metric bind` 接受项目内 CSV/JSON 常规文件，不接受逃逸路径或工作区内部状态。CSV 首列为行标签；例如 `ours,78.4` 在 `model,acc` 表头下生成 `ours_acc`。JSON 可以是扁平对象，或含 rows/scalars/claim_direction 的结构。MetricCard 存 SHA-256、行、标量、上次值、方向、关联 Issue、紧凑 Markdown 表和更新时间。

显式传给 `bind_metric` 的标量覆盖同名解析值，后续 `sync` 保留覆盖。绑定表格仍展示源文件中的原始行，不改写实验数据。

`metric sync` 读取内容后按同一份字节计算哈希和解析。一次事务更新全部受影响的草稿；未变化不追加事件。符号反转、相对变化至少 5%、丢失旧标量或显式方向改变均需复核措辞。终检检查未同步源和 stale 原因；复核后通过 `save_draft` 确认新版措辞。源文件缺失或损坏不静默忽略。
