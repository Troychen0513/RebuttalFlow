# v2 数据与状态

`schema_version: "2.0"` 在 `.rebuttal/config.yaml`。七个领域模块：workspace、review、issue、recon、metric、response、feedback。Issue 状态为 open、in_progress、drafted、ready、deferred；不需要审批、actor 或手动版本号。

事务持有 `state/.lock`，重放既有事件，验证整个变更集，再向 `events.jsonl` 追加一条带 schema、ID、序号、时间和变更内容的事件，并 fsync。最后用临时文件 + fsync + replace 写入 `state/snapshot.json` 及领域投影。一个实验源的变化和关联草稿在同一事件中提交。

`reviews/raw_snapshot.json` 是只读审稿快照；Issue 必须逐字引用对应审稿人，不可改变来源。其他投影在 `refs/`、`metrics/`、`drafts/`、`feedback/`。配置独立可编辑，不能用修改派生 JSON 的方式改变状态。

损坏或丢失的投影用 `rebuttal state rebuild` 重建。事件缺行、截断、重复 ID 或非法序号时必须失败，不截断历史。旧版工作区只提示在新目录初始化，不尝试就地迁移。

## 评分与追问

评分及置信度分别保留原值与量表。新导入的量表随初始 review 事件冻结；旧事件按原有配置解释，不迁移。后续评审文本是独立的、带 reviewer 和内容哈希的不可变 follow-up，不得更改首轮快照。Issue 的逐字引用可以来自同一审稿人的任一轮，但不能跨文本拼接。

导师批注和盲审意见可以重试。重复提交相同的处理结果不会追加事件。重新导入已处理的原始意见会保留当前状态，同一 ID 携带不同意见内容时会报错。
