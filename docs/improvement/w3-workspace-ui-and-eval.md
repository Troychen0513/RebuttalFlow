# 改进专题 3：极简 3 视图本地检查台、5 分钟上手与对比评测（Phase W4 / W5）

> **对应规划章节：** [v0.2 轻量化规划 §6, §8 & §9 (Phase W4, W5)](../design/integrated-rebuttal-workspace-v0.2.md)  
> **关联现有规范：** [网站规范](../development/website.md) · [本地桥接 README](../../website/bridge/README.md) · [工程验证](../development/verification-and-testing.md)

---

## 1. 极简本地检查台：3 视图伴侣工具，而非 7 页面重型平台（Phase W4）

### 1.1 设计克制原则

真实研究者在 Rebuttal 期间大部分时间都在 **Codex / Claude Code / 编辑器 / 终端** 里工作，不需要另一个复杂前端来接管日常编辑。  
因此，我们把原本的 7 视图重型 Web UI 大幅收敛为 **3 视图极简本地检查台**（`rebuttal ui --project-dir /path/to/paper`，由 `website/bridge/server.py` 升级而来）：

- **定位为“只读优先 + 3 门确认”的可选视觉伴侣**：不打开 UI 也能用 CLI / MCP 完成 100% 工作流；打开 UI 的价值是在 30 秒内看清全局进度、跨 Reviewer 影响和最终提交预览。
- **零第二事实源 & 全量安全红线**：直接读取 `.rebuttal/` 的 `Projection` 与 `compute_next_actions()`，所有确认动作走 Python `Controller`；仅绑定 `127.0.0.1`、严格同源 Origin + CSP 校验、**绝不从浏览器绕过 Gate 3 独立发布边界**。
- **保留现有官网在线静态沙盒**：GitHub Pages 仍保留免安装在线演练，用于 1 分钟直观展示核心价值（特别是「反例触发跨 Reviewer 标脏」）。

### 1.2 极简 3 视图信息架构

统一布局：**顶部项目状态栏（论文名 / 截止倒计时 / 3 视图切换）+ 主工作区 + 右侧按需滑出的上下文抽屉（永远保留不可变评审原话与等价 CLI 命令）**。

| 视图 | 合并覆盖的用户心智 | 核心展示内容 | 仅暴露的高价值交互（均经 Controller） |
| --- | --- | --- | --- |
| **1. Board（总览与计划板）** | Issues + Plan + Next Actions | 待办焦点队列（`Next Actions`）、按 Reviewer/Cluster 分组的问题清单（**原话与解释并排**）、6 类策略标签、阻塞与 `stale` 红点、近期事件流 | **Gate 1 批量确认**（勾选确认多条 Issue / Cluster / Strategy）；复制等价 CLI 命令 |
| **2. Impact & Evidence（证据与跨评审影响）** | Evidence（本地 + BYOE）+ Edits（BYOM）+ Adaptive Loop | 本地受控 Run 与 **BYOE 外部导入结果**（显式区分 `local_controlled` vs `external_import` 徽章）、**BYOM 论文 diff**、右侧实时 **Impact Preview**（展示该证据牵动的全部 Reviewer、Claim、论文改动与草稿）及策略演进链（`v1 → superseded → v2`） | **Gate 2 异常/反例转向确认**（`supports / weakens / refutes / inconclusive` 核验与策略切换） |
| **3. Review & Submit（回复对比与终稿签发）** | Replies + Consistency Audit + Approval | 按 Reviewer 并排展示 `ResponseBlock` 与关联证据/改稿徽章、醒目的 `stale` 与 `cross_reviewer_drift` 警示、确定性审计报告（覆盖率 / 字数 / 匿名性）、历史草稿 diff 与本地提交预演 | 一键运行 `run_audit`；执行 **Gate 3 内容 Hash 签发前核对**（正式发帖保持独立安全边界） |

---

## 2. 黄金多评审样例：还原真实 7 天 Rebuttal（Phase W5）

在 `tests/fixtures/` 与 `examples/` 中构建一个高度贴近真实顶会（明确标注合成数据）的多评审黄金样例，同时服务于自动化集成测试、在线沙盒演练与对比评测。

包含 **3 位评审（R1, R2, R3）** 与以下 6 类最能体现 RebuttalFlow 价值的现实场景：
1. **跨 Reviewer 重叠关切（Cluster）**：R1 质疑鲁棒性、R3 质疑多随机种子稳定性 → 归入同一 `IssueCluster`，共享证据并联动两封回复。
2. **已有证据直答（不盲目补实验）**：R1 某疑问原论文 Appendix 已有表 → `clarification` 策略引用 `existing_evidence_refs`，零算力直答。
3. **BYOM 论文修改同步**：R2 指出符号歧义 → 直接在本地修改 `.tex` 并通过 `record_manuscript_change` 同步 diff（不强制本机装 LaTeX 也能记录）。
4. **BYOE 外部集群结果导入 + 反例反转策略（核心高光时刻）**：R2 要求的噪声/无序对照实验假设在外部 Slurm 集群跑完，以 CSV/JSON 通过 `record_external_result` 导入；结果显示优势反转（`refutes` / `weakens`）→ `evaluate_impact` 自动标出牵动的 R1 与 R3，触发 **Gate 2** 策略降级为「限定适用范围 + 诚实披露反例」，并自动标脏关联论文改动与两封回复草稿。
5. **跨 Reviewer 口径漂移拦截**：故意只更新 R1 回复而漏改 R3 回复，验证 `run_audit` 确定性拦截 `cross_reviewer_drift`。
6. **诚实披露未完成大实验**：保留一条 Rebuttal 周期内无法完成的大规模基准，显式标为 `limitation_acknowledged` 并附理由，验证审计放行诚实披露而拦截静默漏答。

### 2.1 现实中断与变更注入清单（验证为何比纯 Chat/Skill 稳）
1. 做到一半关闭 Codex 会话，换新会话或切换 Claude Code 继续（验证零记忆丢失、零重复贴评审）；
2. 导入外部集群（BYOE）负面结果，验证自动触发 Gate 2 并标脏旧草稿；
3. 在 Overleaf/本地修改论文表格后同步（BYOM），验证旧回复与旧审批自动标脏；
4. 导入新版 `ReviewSnapshot` 改动其中一条审稿意见，验证精准标脏对应 Issue；
5. 草稿写完后手动改一个数字，验证 Gate 3 旧审批立即失效。

---

## 3. 打造公信力：公平的对比评测方案（Phase W5）

为了真正说服开源社区与学术同行，评测**既测质量防错，也必须如实测上手摩擦与开销**：

### 3.1 评测基线（同模型家族、同论文仓库、同评审集、同预算）
- **Baseline A（Plain Prompt）**：Codex + 常规提示词完成全部 Rebuttal。
- **Baseline B（Strong Rebuttal Skill）**：Codex + 精心打磨的 Rebuttal Skill 与本地 Markdown 清单（**严禁刻意削弱基线**）。
- **Baseline C（Codex + RebuttalFlow MCP/Thin Skill）**：在 Codex 中直接以 Tier 2 原生模式接入 RebuttalFlow。

### 3.2 核心评测指标（质量 + 防错 + 摩擦透明披露）

| 维度 | 衡量方式 | 为什么重要 |
| --- | --- | --- |
| **跨 Reviewer 矛盾与陈旧拦截率** | 在注入反例与晚改论文后，漏改关联 Reviewer、引用过期数字/表格的次数 | **核心差异化主指标** |
| **问题覆盖与科学诚实度** | 独立专家盲评：子问题遗漏数、是否如实反映负面/受限结果、回复与修稿质量 | **核心研究质量主指标** |
| **证据溯源率** | 回复中实验性断言可准确回溯到真实运行或外部导入文件的比例 | 防止幻觉与数字越界 |
| **上手与协调摩擦（关键！）** | 首次配置耗时、人工复制粘贴/手动对齐次数、总人工墙钟时间 | **检验轻量化是否真的省心** |
| **综合开销** | Token 消耗与端到端耗时（**透明披露 RebuttalFlow 带来额外开销或不占优的场景**） | 赢得社区与同行信任 |

> **严谨性声明**：单篇合成论文只作功能演练；正式对外发布对比结论前，应在多篇公开 OpenReview 论文（不同子领域）上运行盲评并公开评测脚本与成本数据。

---

## 4. 痛点导向的 README 与 5 分钟上手改造（Phase W5）

当核心能力跑通后，按「先击穿痛点、5 分钟见效、再展架构」的顺序重构 `README.md` / `README.zh-CN.md`（严格区分已实现与规划中能力）：

1. **一句话钩子**：*Keep your Codex/Claude Code workflow. Never ship a contradictory or ungrounded rebuttal again.*（继续用你熟悉的 Codex/Claude Code，但再也不怕跨评审自相矛盾、漏答问题或把反例写错。）
2. **三件真实惨案（痛点共鸣）**：R1 与 R3 数字打架 / 补实验跑出反例却忘了改另一封信和正文 / 聊了 15 个会话搞不清哪条意见还没回。
3. **3 档 5 分钟渐进上手（直接给可复制命令）**：
   - **30 秒试毒（Tier 1）**：直接 `rebuttal review import-text reviews.md` 或已有表格跑 `rebuttal audit`，先抓矛盾与漏答；
   - **60 秒原生接入 Codex / Claude Code（Tier 2，推荐）**：运行 `rebuttal setup codex --write`（或 `claude`），在自己论文目录里直接开干，支持 Slurm 外部结果（`rebuttal evidence import`）与 Overleaf/Git 改稿（`rebuttal manuscript sync`），写完一键 `rebuttal export` 直接粘贴到 OpenReview；
   - **完整受控实验与本地 3 视图检查台（Tier 3，按需）**：开启 Protocol Lock、Worktree 与 `rebuttal ui`。
4. **30 秒高光 GIF / 交互演示**：展示「导入外部反例结果 → 自动标红 R1 & R3 漂移 → 策略转向 → 审计清零」。
5. **透明边界与对照数据**：坦诚说明确定性审计边界（工程溯源 ≠ 科学真伪）、外部导入标记，以及与纯 Skill 的实测对比。

---

## 5. W4 / W5 验收清单

- [x] `rebuttal ui` 直接打开任意本地 `.rebuttal/`，3 个视图可查看进度、影响与待核对项；黄金样例也可全程不用 UI。30 秒理解时间尚未做人测。
- [x] Playwright 浏览器测试覆盖 3 个核心视图及 Gate 1 批量确认、Gate 2 反例转向展示与 `cross_reviewer_drift` 阻断状态。
- [x] 黄金多评审样例（含 BYOE + BYOM + 反例反转 + 漂移拦截）在 CLI 与 MCP 两条路径均可复现。
- [ ] 陌生测试者（未读过架构文档）可在 5 分钟内完成 Tier 1 或 Tier 2 首次上手并跑通一次真实审计。（未招募陌生测试者；不以脚本耗时代替。）
- [x] 产出可复现的 `Codex + Strong Skill` vs `Codex + RebuttalFlow` [A/B/C 脚手架与报告](../../examples/eval_harness/)已运行准备与汇总；尚无真实模型对照结果。
