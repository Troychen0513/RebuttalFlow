# 改进专题 3：持久化集成工作台 UI、端到端演示与评测体系（Phase W3 / W7）

> **对应规划章节：** [v0.2 规划 §4, §8, §11, §12, §13, §17](../design/integrated-rebuttal-workspace-v0.2.md)  
> **关联现有规范：** [网站规范](../development/website.md) · [本地桥接 README](../../website/bridge/README.md) · [工程验证](../development/verification-and-testing.md)

---

## 1. 本地工作台演进：从「单次会话画布」升级为「持久化项目集成工作台」

### 1.1 现状分析

当前 `website/` 包含两部分极好的可复用基础：
- 前端（React + Vite + TypeScript + `@xyflow`）：位于 `website/src/components/studio/`，目前展示静态沙盒演练或单次会话的节点画布；
- 本地桥接（Python `ThreadingHTTPServer`）：位于 `website/bridge/server.py`，已具备严格的安全基线（仅绑定 `127.0.0.1`、同源 Origin 校验、CSP 安全头、Git 仓库外私有目录保护），但目前仅支持内存临时 `/api/sessions`（单次 OpenReview design-only 会话）。

### 1.2 目标形态：Persistent Local Project Workspace

保留现有在线静态沙盒用于官网「免安装体验」，同时将本地桥接与前端升级为**持久化项目工作台**（命令示例：`rebuttal ui --project-dir /path/to/paper` 或升级 `website/bridge/server.py --project-dir ...`）：

- **零第二事实源**：后端直接读取 `.rebuttal/` 的 `Projection`（通过 `Project.session()` 与 `compute_next_actions()` 生成只读视图模型），所有确认/修改按钮都调用 Python `Controller`，失败直接返回结构化诊断。
- **保留全部安全红线**：仅监听 `127.0.0.1`、禁止跨站请求、禁止前端直接读写任意文件系统路径、**正式发布仍不允许绕过人工内容 Hash 审批**。

### 1.3 七视图信息架构（渐进式实现：先只读，后受控操作）

建议布局：**左侧导航 + 主工作区 + 右侧上下文抽屉（永远可回看原始审稿引文与来源链接）+ 底部/侧边活动时间线（来自 `events.jsonl`）**。

| 视图 | 优先级 | 核心展示内容 | 首期交互动作（均经 Controller） |
| --- | --- | --- | --- |
| **1. Overview（项目总览）** | P0 (W3) | 论文标题/会议/截止日、Issue/Task/Response 进度汇总、待人工决策队列（`Next Actions`）、阻塞与 `stale` 预警、近期事件流 | 一键跳转到对应待处理实体；复制等价 CLI 命令 |
| **2. Reviews & Issues（审稿与问题）** | P0 (W3) | 按 Reviewer 和 `IssueCluster` 分组展示；**左侧不可变原文引文 vs 右侧 Agent 解释**；标注来源 Note ID 与处置状态（`disposition`） | 确认/修正 Issue 解释；确认/合并/拆分 Cluster |
| **3. Issues & Strategies（策略工作区）** | P0 (W3) | 每条 Issue 或 Cluster 的候选策略、推荐理由、引用的已有证据、所需动作、风险与**策略演进时间线（v1 → superseded → v2 及触发证据）** | 确认/拒绝策略；审核并确认 `StrategyReevaluation` 策略转向 |
| **4. Research（研究与实验任务）** | P0 (W3) | 任务生命周期看板（`Proposed → Needs Approval → Approved → Dispatched → Running → Results → Evidence Review → Completed`）、锁定协议参数、Worktree 代码 diff、运行日志/指标、证据完整性校验报告，以及**右侧实时 Impact Preview（展示该证据影响的跨 Reviewer Issue/Strategy/ManuscriptChange/ResponseBlock）** | 审批实验协议；人工核验 `Evidence` 与确认 `Claim` 映射（含 `supports/weakens/refutes/inconclusive`） |
| **5. Manuscript（论文修改）** | P1 (W4) | 当前 `PaperBuild` 与 Git Commit、`ManuscriptChange` 列表与 diff、受影响的 `Claim`、`.aux` 标签索引与编译诊断 | 登记/核对论文改动；查看关联回复是否陈旧 |
| **6. Responses（回复起草）** | P1 (W4) | 按 Reviewer 组织的 `ResponseBlock`、显式关联的 Issue / Strategy / Evidence / ManuscriptChange 徽章、`stale` 警示、Author/Critic 审校意见 | 对比历史草稿；核查缺失引用或未覆盖问题 |
| **7. Audit & Submit（审计与提交预演）** | P1 (W7) | 覆盖率审计、证据溯源、跨 Reviewer 一致性、会议字数/匿名性检查、一次性审批状态与最终本地提交预演 | 运行确定性 Audit；生成审批前核对清单（最终提交保留独立安全门） |

---

## 2. 黄金多评审样例与新一代端到端 Demo（Phase W0/W7）

### 2.1 黄金测试夹具（Golden Multi-Reviewer Fixture）

在 `tests/fixtures/` 与 `examples/` 中构建一个标准多评审合成样例（明确标注为合成数据，非真实论文结果），同时服务于自动化集成测试、工作台演示与对比评测：

至少包含 **3 位评审（R1, R2, R3）** 与以下 7 类真实科研场景：
1. **跨 Reviewer 重叠问题（Cluster）**：R1 质疑鲁棒性、R3 质疑统计稳定性 → 归入同一 `IssueCluster`，生成 **1 个共享实验任务**，一处证据同时支撑两封回复。
2. **已有证据即可澄清**：R1 某问题在原论文 Appendix 已有数据 → 选择 `clarification` 策略并引用 `existing_evidence_refs`，**不启动实验**。
3. **纯写作/表述修改**：R2 指出某公式符号歧义 → 选择 `writing` 策略，记录 `ManuscriptChange` 与编译检查。
4. **轻量分析任务（无新训练）**：R2 质疑某子集误差分布 → 选择 `analysis` 策略（对已有日志做统计分析产出 `Evidence`）。
5. **负面/不确定实验结果反转策略（核心高光时刻）**：R2 要求的某项补充对照实验运行后发现原方法在无序/噪声条件下优势反转（`contradicting` / `inconclusive`）→ 系统保留完整运行记录、标脏关联策略与草稿、触发策略修订为「限定适用范围 + `limitation_acknowledged`」、同步修改论文主张与回复正文。
6. **跨回复论文改动联动**：一处论文表格/章节修订同时影响 R1 和 R3 的回复，更新后自动标脏对应草稿直到重新审计通过。
7. **部分未解决问题的诚实披露**：保留一条无法在 Rebuttal 周期内完成的大规模实验，显式标为 `limitation_acknowledged` 或 `partially_addressed` 并附理由，验证审计允许诚实披露而拦截隐瞒漏答。

### 2.2 故障与变更事件注入清单

在端到端验收与评测脚本中注入以下 5 个现实中断事件，验证工作空间的持久化与恢复优势：
- 中途关闭 Agent 会话并换新会话（或换另一个 Agent）恢复；
- 某次实验运行中途失败或输出残缺指标；
- 导入新版 `ReviewSnapshot`，修改其中一条评审内容；
- 草稿已写完后更新关联 `Evidence`（应触发 `stale` 并阻断旧审批）；
- 草稿已写完后提交新的 `ManuscriptChange` / `PaperBuild`（应触发 `stale` 并要求复检）。

---

## 3. 产品价值证明：Codex + Skill vs. Codex + RebuttalFlow 评测方案

为避免自说自话，建立可复现的受控对比实验：

### 3.1 评测基线（同模型家族、同论文仓库、同评审集、同算力预算）

- **Baseline A（Plain Prompt）**：直接使用 Codex + 常规提示词完成全部 Rebuttal 流程。
- **Baseline B（Strong Rebuttal Skill）**：使用 Codex + 精心编写的 Rebuttal Skill 与辅助脚本（**禁止刻意削弱 Skill 基线**）。
- **Baseline C（Codex + RebuttalFlow）**：在 Codex 中通过 Thin Skill + CLI/MCP 接入 RebuttalFlow 持久化工作空间。

### 3.2 核心评测指标

| 维度 | 衡量方式 | 主/次定位 |
| --- | --- | --- |
| **最终回复与修稿质量** | 独立专家盲评（对系统条件设盲）：问题回应充分性、科学诚实度、论文改动质量 | **核心主指标** |
| **问题覆盖与显式处置率** | 有明确 `disposition` 且未被静默遗漏的评审问题占比 | 核心指标 |
| **证据溯源率** | 回复中实验性断言可准确追溯到真实运行与有效证据的比例 | 核心指标 |
| **论文—回复一致性** | 跨 Reviewer 矛盾陈述与过期引用/陈旧草稿检出数 | 核心指标 |
| **中断恢复与连续性** | 注入会话中断/失败/审稿更新后，恢复成功率与重复工作量 | 工程解释指标 |
| **研究者协调成本** | 人工复制粘贴次数、手动上下文同步次数与总耗时 | 体验指标 |
| **综合开销** | Token 消耗、计算耗时与端到端墙钟时间（如实报告 RebuttalFlow 带来的额外开销与不占优的场景） | 公平性约束 |

> **科学严谨性声明**：单篇论文上的结果只构成原型演示（Demonstration），不宣称普遍统计显著优势；正式论文或发布评估需覆盖多篇论文/多会议并做盲评与成本透明披露。

---

## 4. README 与对外文档升级清单（Phase W7，待核心功能落地后同步更新）

待 W1–W5 核心能力跑通、Demo 成型后，按以下结构重写 `README.md` 与 `README.zh-CN.md`（**严格区分已实现与规划中能力，不提前夸大未落地功能**）：

1. **一句话定位**：*From Reviews to a Stronger Paper.* —— 一体化的 Rebuttal 集成工作空间，把评审反馈转化为研究动作、受控实验、论文修改与有据可查的回复。
2. **核心痛点**：Rebuttal 不是一次聊天写作，而是横跨 OpenReview、Coding Agent、实验脚本、LaTeX 论文与回复草稿的长期协作工程；碎片化协作导致上下文丢失、重复实验、回复与论文脱节。
3. **产品解决方案（三大支柱）**：项目中心工作空间 + 统一接口平面（CLI / MCP / Thin Skill / 本地工作台 / 外部 Agent 适配）+ 一体化闭环工作流。
4. **完整闭环流程图与真实案例故事**：聚焦「跨 Reviewer 共享任务 + 已有证据直答 + 负面结果反转策略并联动全项目」。
5. **与 Codex / Claude Code 协同方式**：不替代你的 Coding Agent，而是给它一个持久、可审计的项目大脑。
6. **确定性边界声明**：明确区分「确定性工程校验（ provenance / 覆盖率 / 协议一致 / 陈旧检测 / 审批绑定 ）」与「仍需人类裁决的科学判断」。
7. **分阶段快速开始**：支持「仅导入评审梳理问题 → 仅核对已有证据表格 → 接入 Agent 与实验 → 启动本地集成工作台」的渐进上手路径。
8. **开发与架构入口**：指向 `AGENTS.md`、`docs/development/` 与 `docs/improvement/`。

---

## 5. W3 / W7 验收清单

- [ ] 本地工作台可直接打开任意本地 `.rebuttal/` 项目目录，断网离线可用。
- [ ] 在不阅读任何原始 JSON/YAML 文件的情况下，研究者能通过 Overview 在 30 秒内回答：共有多少问题、哪些未解决、哪些草稿陈旧、下一步该做什么。
- [ ] UI 中每条 Issue 永远并排展示不可变原话与 Agent 解释；所有陈旧草稿/证据均带醒目状态徽章。
- [ ] 黄金多评审样例跑通完整 13 步闭环（含负面结果反转策略与跨 Reviewer 联动），且 CLI-only 与 UI 两条路径均可复现。
- [ ] Playwright 浏览器测试覆盖本地持久化工作台核心视图与受控确认流。
