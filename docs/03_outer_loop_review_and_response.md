# 03. 外环模块设计规范（Review、Triage、论文修改与 Response）

> **对应原设计稿章节：** 第 5、8 章  
> **对应代码包：** `rebuttalflow.outer_loop`（`ingestion`、`triage`、`paper`、`drafting`、`linters`）

---

## 1. L1：Review Ingestion（只读接入与快照）

### 1.1 适配器边界（`outer_loop/ingestion/`）
- 定义统一抽象协议 `ReviewSource`，v1 提供 `OpenReviewReadOnlyClient`（封装官方 OpenReview Python Client）与 `LocalJsonReviewSource`（用于离线开发与测试）。
- 对作者可见的评审，作者在独立终端用 `rebuttal review sync FORUM_URL` 登录官方 API；程序按该账号的可见性自动分页归档，不要求导出或粘贴。此入口只允许认证与只读检索，不接收配置文件、命令行或 Agent 环境中的凭证，不缓存登录令牌，不调用 Publisher 或外部 Worker。匿名轮询不得以较窄视图覆盖作者快照。
- **不硬编码会议规则**：不同会议（ICLR/NeurIPS/ICML 等）的 Invitation 路径、Note 字段结构各异，必须先通过 `inspect_invitations(forum_id)` 探测实际结构，再生成 `.rebuttal/config.yaml` 中的会议规则草稿，且标记 `verified_by_human: false`，待人工核验后生效。

### 1.2 核心只读接口
| 方法 | 职责 |
| --- | --- |
| `fetch_forum(forum_id)` | 拉取主投稿与元信息 |
| `fetch_reviews(forum_id)` | 拉取所有 Official Review Notes |
| `fetch_discussion(forum_id)` | 拉取评论、Meta-review 与 Discussion 线程 |
| `inspect_invitations(forum_id)` | 探测当前 Forum 支持的回复 Invitation 与字符/格式约束 |
| `poll_updates(forum_id)` | 对比本地最新快照，识别新增、编辑或删除的 Note |

### 1.3 快照、去重与变更追踪规则
1. **原始数据不可变**：每次拉取落盘到 `.rebuttal/raw_reviews/snapshot_YYYYMMDD_HHMMSS/`，保存原始 JSON，禁止用模型总结覆盖原文。
2. **元数据索引**：更新 `raw_reviews/manifest.json`，记录 `snapshot_id`、`fetched_at`、`forum_id`、`source`、`note_hashes`。
3. **增量 Diff 与去重**：按 `(note_id, mdate/tcdate, content_hash)` 去重；若某条 Review 被 Reviewer 编辑或删除，保留旧快照，生成 `review_diff` 报告并触发受影响 Issue 的状态提示（`needs_human_review`）。
4. **Prompt Injection 隔离**：所有审稿文本在送入任何 Agent 上下文前，必须包裹在显式数据边界标签中（标明 `UNTRUSTED_REVIEW_DATA`），严禁将审稿内容解析为系统指令或工具参数。

---

## 2. L2：Triage & Planning（拆解、聚类与三路路由）

### 2.1 结构化提取契约（`outer_loop/triage/`）
Triage 过程由强推理 Agent 执行认知分析，但输出必须经过 Pydantic Schema 校验并交由 Controller 落盘，且强制区分四类信息：
1. **`original_quote`**：Reviewer 原始逐字摘录（与 `source_note_id` 绑定，校验其确为原文子串）。
2. **`concern`**：Agent 对 Reviewer 意图的解读。
3. **`response_strategy`**：Agent 建议的应对方案。
4. **`assumptions`**：尚不确定的前提与待人工拍板项。

### 2.2 跨 Reviewer 聚类
- 支持将多位 Reviewer 的相似关切归入同一个 `cluster`（如 `scalability`、`baseline_comparison`），便于统一规划共享的实验 `Task` 或在 `General Response` 中集中回应。
- 聚类后仍保留每个原子 `Issue` 的独立 ID 与状态，确保最终逐条回复不遗漏子问题。

### 2.3 三路任务路由规范
每个经人工确认（`human_confirmed: true`）的 Issue 必须路由到以下三条路径之一（或组合）：

| 路由类型 | 适用场景 | 必须产出的结构化内容 |
| --- | --- | --- |
| **Clarification** | 论文已有内容，但审稿人未注意或表述不够清晰 | 精确章节/公式/表格位置、相关原文摘录、建议澄清文本、是否需要小幅修改正文 |
| **Writing / Theory** | 需补充解释、理论证明、Limitation 讨论或改写正文 | 修改目标、关联定义/命题/参考文献、目标修改位置、需人工确认的理论假设 |
| **Empirical** | 需新增实验、Baseline、消融、效率或鲁棒性测试 | 草案态 `TaskSpec`（交由内环 L3 校验并进入 Protocol Lock）、资源预算、验收标准 |

---

## 3. L5A：论文修改与构建管理（`outer_loop/paper/`）

回复信与改稿是两种交付物。`workflow run --response-only` 显式选择只交回复信，选择随工作流持久化。未登记论文构建时跳过编译，不声称已修改论文、不绑定虚构 PDF；仍执行实验协议、证据与 Claim 校验、审校、文本哈希审批和发布隔离。已有构建仍须验证，默认改稿工作流不变。

论文源码（LaTeX / BibTeX）由 Git 管理，Harness 提供受控构建与追踪能力：

1. **分支隔离**：论文修改默认在独立 Git 分支或 Worktree（如 `rebuttal/paper-rev`）中进行，所有改动必须产生可审阅的 Git diff。
2. **可选修订高亮宏**：支持检测/配置修订宏（如 `\newcommand{\rev}[1]{\textcolor{blue}{#1}}`），并根据 `config.yaml` 中会议规则在最终提交前检查是否需要关闭或移除高亮。
3. **确定性编译**：封装 `latexmk` 执行 PDF 编译，归档编译日志（检测 Undefined references / citations / overfull 严重告警）。
4. **版本锚定**：每次编译成功记录 `(paper_git_commit, pdf_sha256, compiled_at, aux_labels_index)`；提取 `.aux` 文件中的真实 `\label` → 编号映射（Section / Table / Figure / Equation），作为下游 Linter 的事实依据。
5. **人工审阅 Diff**：支持调用 `latexdiff` 生成对比 PDF，供人类审阅所有文字与图表改动。

---

## 4. L5B：Response Synthesis 与 Author/Critic 审校（`outer_loop/drafting/`）

### 4.1 上下文组装（Draft Generation）
Author Agent 起草回复时，Harness 负责组装只读上下文包：
- 原始 Review 全文与目标 `Issue` 列表。
- 已确认的响应策略。
- 关联的 **`validated` 状态 Evidence**（禁止将未验证或失败 Run 包装为已证实证据）。
- 论文修改的 Git diff 与 `.aux` 提取的真实章节/图表编号。

草稿写入 `.rebuttal/drafts/`（`general_response.md`、`reviewer_<n>.md`），并通过 `ResponseBlock` 记录每个段落与 `issue_ids`、`evidence_ids`、`paper_edit_locations` 的显式映射。

### 4.2 Critic Agent 对抗审查
Critic Agent 在独立 Prompt 角色下读取 `drafts/`、原始 Review 和 `Evidence` 摘要，输出结构化审查报告至 `.rebuttal/audits/`，重点检查：
- 是否直接回应了 Reviewer 核心 Concern，有无遗漏子问题或回避质疑。
- 是否存在过度声称（Overclaiming）或证据与结论不匹配。
- 语气是否客观专业、无防御性措辞。
- 是否交代了必要实验设置与仍存在的限制。

> **铁律**：Critic 的结论仅作为修改建议（Advisory），**绝不替代** Evidence Checker 和确定性 Linter。

---

## 5. L5C：Deterministic Linters 与 Audit Report（`outer_loop/linters/`）

所有 Linter 必须为 **100% 确定性 Python 规则**（零 LLM 依赖），输出结构化检查结果（`PASS | WARN | FAIL`）并汇总为 `.rebuttal/audits/audit_report.md` 与 JSON 报告。

| Linter 名称 | 检查内容 | 失败级别 |
| --- | --- | --- |
| `char_limit_linter` | 按会议规则计算每条回复的字符数/词数与 Markdown 格式限制 | `FAIL`（阻断发布） |
| `coverage_linter` | 检查是否覆盖所有 Reviewer 与所有非 `rejected` 状态的原子 Issue | `FAIL` |
| `evidence_ref_linter` | 检查回复中引用的所有 `E###` 是否存在且状态为 `validated`；禁止引用未完成实验为既成事实 | `FAIL` |
| `latex_ref_linter` | 基于最新编译的 `.aux` 索引与 PDF 验证回复中提到的 Table/Figure/Section/Eq 编号真实存在（不依赖纯正则猜测） | `FAIL` |
| `latex_build_linter` | 检查最新论文编译是否成功、无未定义引用（`??`） | `FAIL` |
| `anonymity_linter` | 扫描 PDF 元数据（Author/Creator）、回复与论文中的非匿名链接（如个人 GitHub/主页）、致谢与机构线索 | `FAIL / WARN`（并始终附带「仍需人工复核」声明） |
| `version_sync_linter` | 校验回复草稿绑定的 `pdf_hash` 与当前最新编译 PDF 的 `sha256` 一致 | `FAIL` |

只有当所有 `FAIL` 级 Linter 全部通过后，Controller 才允许对应 `ResponseBlock` 与 `Issue` 进入 `audited` 状态，进而申请人工审批。

### 5.1 已有结果的独立回复审计

`rebuttal draft evidence-audit` 是独立的只读核对，不读取或修改工作流状态。三个本地 YAML/JSON 输入分别提供审稿原文摘录、带来源与适用条件的既有数值结果、以及草稿正文和逐字锚定的主张。作者显式标注每条主张对应的审稿摘录和数值比较。

比较只在同一个结果表、同一指标单位、同一条件内进行；省略条件时，逐一检查该表所有已导入条件，不能静默跳过缺失结果。有一条反例即标记 `contradicted`；没有反例、但结果或映射缺失时标记 `insufficient`；所有映射比较成立才标记 `supported`。报告保留原始摘录、主张原文、来源、观测值及三个输入的 SHA-256。审稿映射仅表示已关联，不代表回复充分。

这不抽取或解释任意自然语言，不检验统计显著性，也不把作者提供或论文发表的数字标记为框架内的 `validated` Evidence；报告不能用作发布审批。使用示例见 [CLI 指南](cli-guide.md#audit-a-draft-against-existing-results)。
