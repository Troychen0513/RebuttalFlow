# RebuttalFlow Project Page 设计与实施方案

> **目标**：为 RebuttalFlow 设计并落地一个兼具**顶会科研 Project Page 叙事质感**与 **Excalidraw 手绘机制图美学**的项目主页（Project Page），让研究者、审稿人和开源用户在 30 秒内看懂 RebuttalFlow 解决什么问题、机制如何运作、证据如何可复核，并能一键进入交互工作台（Studio）与公开审计案例。
>
> **风格来源**：迁移自用户本地 Codex Skill `excalidraw-scientific-illustration`（与论文框架图 [rebuttalflow-architecture.png](../assets/rebuttalflow-architecture.png) 保持同一套视觉语言）。  
> **配套开发提示词**：见 [prompt.md](./prompt.md)（可直接复制给 Codex / Claude Code / Antigravity 实施与精修）。  
> **现有工作台规范**：见 [网站规范（website.md）](../development/website.md) 与 [website/README.md](../../website/README.md)。

---

## 1. 为什么需要 Project Page，以及它与现有 Studio 的关系

当前 `website/` 是一个以工具画布为核心的 **Interactive Workflow Studio**（打开首屏即进入 React Flow 节点工作台）。这对已经了解项目的用户很直观，但对首次从 GitHub、论文或分享链接点进来的读者，缺少一个完整的**科研项目主页叙事层**：

- 缺少学术主页标准的一眼识别区（居中标题、定位副标题、资源胶囊栏、全幅 Teaser 机制图、BibTeX 引用）；
- 缺少“问题反差 → 核心机制 → 真实反例 → 可玩工具”的渐进式展开；
- 容易让首次访客误以为这只是一个通用流程图前端，而忽略了 **File-First 状态机、三层判断解耦（Execution ≠ Evidence ≠ Claim）与 Hash 绑定隔离发布** 这些真正的方法贡献。

### 推荐集成架构（SSOT，零重复维护）

| 方案 | 路由与入口结构 | 优缺点与建议 |
| --- | --- | --- |
| **方案 A（推荐）**：现有 `website/` 升级为三视图一体站 | `/` 默认展示 **Project Page（叙事主页）**；顶部导航与 CTA 一键切入 `#studio`（完整交互工作台）与 `#evidence-audit`（Noise2Same 公开案例）；所有静态资源仍通过 `website/dist/` 发布到 `gh-pages` | **首选**。完全复用 `website/` 的 React/Vite/Playwright/GitHub Pages 管线、`workflow-symbols.svg` 图标与双语体系，不拆两套前端，也不破坏 Local Live Bridge |
| **方案 B（备选）**：独立静态 Project Page | 独立页面承载叙事主页，通过外链跳转至 Studio | 仅适合临时静态展示页；长期需要同步维护两份文案、样式和静态快照 |

下文规范默认基于 **方案 A** 编写，同时所有区块与视觉 Token 也完全兼容方案 B。

---

## 2. 优秀 Project Page 对标与取舍

我们从三类公认高水准的学术 / 开源 Project Page 中各取所长，同时明确拒绝哪些常见弊病：

| 参考范式 | 代表案例风格 | 本方案借用什么 | 本方案明确拒绝什么 |
| --- | --- | --- | --- |
| **经典顶会学术主页** | Nerfies / Academic Project Page Template | 居中论文级标题块、作者与开源链接胶囊栏、首屏即见 Teaser 总图、清晰章节锚点、一键复制 BibTeX | 千篇一律的灰白 Bulma 模板感、大段纯文字 Abstract 墙、静态截图堆砌 |
| **交互式科研文章** | Distill.pub / Anthropic Research / Transformer Circuits | 文内嵌入轻量、有结论的交互微件（如“一个问题，两种截然不同的回答”的 v1→Critic→v2 实时对比），让机制可点可查 | 长篇博客式铺陈、只讲概念不给真实输入/输出对照 |
| **Excalidraw 科研手绘风格** | 本仓库 [rebuttalflow-architecture.png](../assets/rebuttalflow-architecture.png) 与 `excalidraw-scientific-illustration` Skill | **整页即框架图的自然延伸**：浅纸底、近黑墨字、柔和浅色虚线分区、复用手绘语义小图标、按机制复杂度分配版面、用真实产物对象替代抽象宣传卡片 | 暗黑霓虹 SaaS 营销页、玻璃拟态模糊大阴影、三列等宽“特色卡片”、彩色正文段落、纯装饰贴纸图标 |

---

## 3. Excalidraw 风格的网页化视觉系统

严格沿用 `excalidraw-scientific-illustration` 的核心取舍顺序：

> **科学正确性 > 语义清楚 > 视觉层级 > 空间组织 > 信息密度 > 一致性 > 装饰**

### 3.1 核心美学翻译（从插图到网页）

1. **白画布，黑字读图**：页面背景是温润的纸白（`#FDFDFB`），所有标题、正文、表格文字统一使用近黑墨色（`#242522`）与次级墨灰（`#49534D`）。颜色的丰富度来自**阶段区的冷暖浅底搭配**与**手绘小图标的局部填色**，绝不靠大面积深色块或彩色长正文。
2. **外虚内实的层次语言**：
   - **高层阶段/机制分区**：浅色柔和底色 + 略深的同色细虚线框（`1.5px dashed`，圆角 `18px`），与架构图中的顶栏、Stage 1/2/3、底栏一一对应；
   - **内部对象/产物卡片**：纯白或近白底（`#FFFFFF`）+ 细实线框（`1px–1.5px solid`）+ 极轻的纸面微投影（`0 2px 0 rgba(41, 56, 45, 0.06)`，禁用弥散 SaaS 阴影）；
   - **安全隔离围栏**：独立红色虚线框（`#E11D48` / `#F4B6BE`），仅用于 `Isolated Publisher` 与故障拦截，不与普通阶段虚线混淆。
3. **按机制而非步骤数分配面积**：不强求所有卡片等宽等高。最核心的贡献——**三层判断解耦（Execution ≠ Evidence ≠ Claim）** 与 **Author ↔ Critic 反例退修**——获得最充分的视觉宽度与交互深度；辅助步骤（如安装命令、路线图）保持紧凑。
4. **用对象与关系增密，降低文字负担**：复用 `website/src/assets/workflow-symbols.svg` 中从 `.excalidraw` 直接导出的 14 个语义小图标（`review`、`triage`、`confirm`、`clarify`、`edit`、`test`、`protocol`、`evidence`、`critic`、`audit`、`publisher`、`controller`、`agent`、`ledger`），配合真实产物片段（审稿摘录、对比表、JSON 判定、Diff 行、文件树）讲清机制。删掉解释性废话后如果读者仍能看懂，就删掉。
5. **状态双编码**：通过（`Supported` / `Pass`）、待人工确认（`HITL Gate`）、阻断/反例（`Contradicted` / `Blocked`）必须同时具备 **局部颜色 + 图标 + 明确短词**，灰阶下依然可读。

### 3.2 配色 Design Tokens（与 `color-system.md` 和 `website/src/styles/tokens.css` 对齐）

| 角色 | 背景色 | 边界 / 虚线色 | 强调 / 图标色 | 使用约束 |
| --- | --- | --- | --- | --- |
| 纸面画布（Page） | `#FDFDFB` | `#DBE0DA` | — | 全局主背景，保持干净呼吸感 |
| 内部产物卡（Surface） | `#FFFFFF` | `#C7D0C9` | `#242522`（墨字） | 承载文档、对比表、Diff 与交互面板 |
| 顶栏 / 适配层（Lilac） | `#EEF0FA` | `#ABA4CE` | `#6E5A9E` | Orchestrator / External Agent 边界 |
| Stage 1 · 审稿与分流（Sky Blue） | `#E3F2FB` | `#7DA9C7` | `#2E749E` | Review / Triage / Clarify-Edit-Test |
| Stage 2 · 实验与证据（Mint Green） | `#E5F4ED` | `#7CB097` | `#2C7A5B` | Protocol Lock / Worktree / Evidence |
| Stage 3 · 撰写与审计（Soft Peach） | `#FFF0E9` | `#D6A082` | `#B86635` | Author ↔ Critic / Lint / Preview |
| 底栏 · 控制器与账本（Soft Sand） | `#FAF5E9` | `#C9BA86` | `#8E7426` | Python Controller / File-first workspace |
| 通过（Pass / Supported） | `#ECFDF5` | `#86DFB8` | `#059669` | 必须配对勾图标 + 文本 |
| 人工门 / 修订（Gate / Revise） | `#FFFBEB` | `#F4CC68` | `#D97706` | 必须配暂停/修订图标 + 文本 |
| 阻断 / 反例（Block / Contradicted） | `#FFF1F2` | `#F4A7B4` | `#E11D48` | 必须配警告/叉号图标 + 文本 |
| 终端 / 账本流（Terminal Well） | `#222C2A` | `#394844` | `#D8E7E1` | 仅限 Quickstart 命令窗与 `events.jsonl` 视图 |

### 3.3 字体与排版层级

遵循 `excalidraw-scientific-illustration/references/typography.md` 的个人风格规范（同时兼顾网页长文可读性与不分发系统字体文件的红线）：

- **手绘展示与机制字体 (`--figure-type`)**：
  `"Comic Sans MS", "Comic Neue", "PingFang SC", "Noto Sans SC", sans-serif`
  - **用途**：页面主标题、区块标题、阶段虚线框标题、机制图短标签、流程步骤动词、微件小标题与图表标注。
  - **实现细节**：优先使用系统原生真 `Comic Sans MS`；在 Linux / 移动端自动回退到已打包的 `@fontsource/comic-neue`（严禁打包分发系统字体文件）。
- **学术正文与可读段落字体 (`--sans`)**：
  `"Plus Jakarta Sans Variable", "PingFang SC", "Noto Sans SC", system-ui, sans-serif`
  - **用途**：Abstract / TL;DR 说明句、表格说明、审稿人原话摘录、脚注与导航栏，保证长句清晰不累眼。
- **代码、哈希与账本字体 (`--mono`)**：
  `"JetBrains Mono", ui-monospace, monospace`
  - **用途**：CLI 命令、文件路径（`.rebuttal/state/events.jsonl`）、SHA-256 哈希、JSON 字段与 BibTeX。

**字号与节奏**（以正文基字号 `B = 16px` 计，阅读容器最大宽 `1080px`）：

| 层级 | 字体族 | 大小 | 样式与对齐 |
| --- | --- | --- | --- |
| Hero 主标题 | `--figure-type` | `clamp(2.2rem, 4.5vw, 3.25rem)` | 居中，墨色 `#242522`，配品牌手绘图标 |
| Section 标题（H2） | `--figure-type` | `1.55–1.75rem` | 左对齐，下方配一条 `48–72px` 短手绘 SVG 下划线（不叠多重描边） |
| Stage 分区标题 | `--figure-type` | `1.15–1.28rem` | 居中或与阶段内容共享左缘，配阶段编号 |
| 内部对象短标签 | `--figure-type` | `0.95–1.05rem` | 紧贴小图标（间距 `6–8px`），短词居中，多行字段统一左对齐 |
| 正文说明 | `--sans` | `1rem`（行高 `1.6`） | 严格控制单段 ≤ 3 行，单列正文行宽 ≤ `68ch` |
| 注释 / 来源声明 | `--sans` / `--mono` | `0.85rem` | 墨灰 `#5B6861`，紧靠对应数据或表格下方 |

---

## 4. 页面信息架构与 8 个核心区块

整体自上而下遵循**“先给全貌 → 再给反差案例 → 展开核心机制 → 提供亲手体验与公开实证 → 给出安装与引用”**的科研阅读动线：

```text
[0. Sticky Header]        Logo + v0.1 | Overview · Example · Mechanism · Studio · Case Study · Cite | EN/中文 · GitHub
[1. Academic Hero]        Centered Title + Tagline + Author/License row + Pill CTA Bar
                          └─ Framed Teaser Figure (rebuttalflow-architecture.png + Lightbox + 3-bullet reading key)
[2. Problem vs Harness]   Compact 2-column contrast strip (Ad-hoc Agent Rebuttal vs Deterministic Harness)
[3. Spotlight Widget]     "One question, two very different answers" (R1-Q01 interactive v1 -> Critic -> v2 + 2x2 reversal table)
[4. 3-Stage Mechanism]    Pastel dashed zones matching the architecture figure (asymmetric width: Stage 2 widest)
[5. Interactive Portals]  Asymmetric twin cards: [A] Launch Interactive Studio (#studio) + [B] Noise2Same Audit (#evidence-audit)
[6. Harness Invariants]   Soft-sand bottom bar: Python Controller · No embedded LLM SDK · Replayable events.jsonl · Isolated Publisher
                          └─ Collapsible Layer 0–5 package dependency diagram
[7. Quickstart & Cite]    Tabbed terminal Quickstart + A->B->C Roadmap strip + Copyable BibTeX card + Minimal Footer
```

### 区块 0：极简吸顶导航栏
- 左侧：`mark.svg` + `RebuttalFlow` + `v0.1` 等宽徽章。
- 中间：轻量锚点与视图入口（`Overview` / `Example` / `Mechanism` / `Studio` / `Case Study` / `Quickstart` / `Cite`），移动端收纳为抽屉菜单。
- 右侧：`EN / 中文` 切换胶囊（全程完整双语）+ GitHub 仓库入口。

### 区块 1：Academic Hero + Teaser 机制总图（首屏核心）
- **居中论文头区**：
  - 主标题：`RebuttalFlow`
  - 一句话核心主张：`From reviewer comments to replies you can defend.`（中文：`从审稿意见，到经得起核查的学术回复。`）
  - 副说明（1 行）：`An external, file-first research workflow harness for academic rebuttals — trace every claim back to the review, locked protocol, and run.`
  - 元信息行：作者（Zhoujun Ye & Contributors）、MIT License、Python 3.11+、Agent-Agnostic（Codex / Claude Code 等外部适配）。
- **学术资源胶囊栏（5 个紧凑 Pill）**：
  1. `▶ Interactive Studio`（主按钮，薄荷深绿 `#306C5C`，一键进入 `#studio` 演练场）
  2. `🔍 Noise2Same Case`（进入 `#evidence-audit` 公开案例）
  3. `GitHub`（仓库源码）
  4. `CLI Guide`（指向 `docs/cli-guide.md`）
  5. `BibTeX`（平滑滚至 `#cite`）
- **Teaser 机制总图框（淡紫蓝虚线装裱）**：
  - 直接展示 `docs/assets/rebuttalflow-architecture.png`（点击可打开干净灯箱或原图查看，保留完整矢量/高清细节）；
  - 图下方配 **3 枚紧凑读图导引标签**（对应蓝/绿/杏三色小圆点 + 图标）：
    - `1. Triage`: 保留原话 ID，分流至澄清、修稿或实验；
    - `2. Evidence`: 锁定协议，严分执行通过、证据有效与主张成立；
    - `3. Audit & Gate`: Author ↔ Critic 退修，Hash 审批后隔离发布。

### 区块 2：为什么需要外部编排 Harness（反差对照带）
- 不用冗长背景段落，用一块紧凑的 **左右对比面板**（浅红淡底 `Ad-hoc Coding Agent` vs 浅绿淡底 `RebuttalFlow Harness`），逐行对齐 4 组关键差异：
  1. **审稿理解**：自由总结易漏子问题 → **原话引用 + 稳定 Issue ID + 人工分流确认**；
  2. **实验执行**：跑出好看数字直接写入回复 → **Protocol Lock + 保留失败运行 + Execution ≠ Evidence ≠ Claim**；
  3. **回复起草**：一次生成易夸大结论 → **Author ↔ Critic 强制退修闭环 + 7 项确定性 Linter**；
  4. **状态与发布**：状态散落对话上下文、凭证混在环境里 → **File-first `events.jsonl` 可重建账本 + 独立 Hash 审批发布器**。

### 区块 3：交互亮点微件 —「One question, two very different answers」
- 灵感源自 Distill.pub，直接取材自 `README.md` 与 `examples/rebuttal_demo/` 中的真实演练样本（**必须清晰标注 `Offline Simulation Fixture · Not Paper Results`**）：
- **上方问题锚点条**（天蓝微底 + `review` 图标）：
  - `R1-Q01`: *"Would the method still win if order didn't matter?"*
- **左半区（45% 宽）：实测结果反转表**：
  - 展示 `Ordered pairs`（Bucketed **82.3%** vs Continuous 74.9%）与 `Unordered pairs`（Bucketed 73.7% vs Continuous **78.0%**）的 2×2 对照表；
  - 用柔和绿/红药丸标出“排序反转（Ranking Reverses）”这一关键反例。
- **右半区（55% 宽）：三态可切换追踪卡**（支持键盘 Tab 与点击切换）：
  1. **`Draft v1`**（琥珀标签 `Omitted control`）：展示初稿片段，高亮仅报 82.3% 的偏颇表述；
  2. **`Critic Verdict: revise`**（紫色标签 `critiques.json`）：展示 Critic 的结构化退回理由（缺少 unordered 对照，范围越界）；
  3. **`Final v2`**（薄荷绿标签 `Accepted · E001 / C001`）：展示终稿片段，高亮同时报告双条件并显式绑定证据编号 `E001` 与主张编号 `C001`。

### 区块 4：三阶段核心机制展开（非对称 Excalidraw 分区）
完全呼应框架图的三色虚线区，用**对象 + 触发条件 + 产物**呈现核心机制：
- **Stage 1 · Review & Triage（天蓝虚线区 `#E3F2FB`）**：
  - 展示“原始引文 → 跨审稿聚类（不丢独立 ID）→ HITL 确认 → 三条明确分叉”的微型视觉路径：
    - `Unclear term` → `Clarify (Cite section)`
    - `Wording / theory gap` → `Revise text (Mark edit site)`
    - `Missing control` → `Plan test (Task spec)`
- **Stage 2 · Protocol, Evidence & Claim（薄荷绿虚线区 `#E5F4ED`，本区视觉重心最宽）**：
  - 左侧：锁定协议（`protocol_hash`、seeds、metrics、budget）+ Git Worktree 路径/时间/GPU 守卫 + **Keep failed runs** 徽章；
  - 右侧：**三层判断解耦对照条**（三张串联白卡，用醒目 `≠` 连接）：
    - `1. Execution Validity`（进程退出码 0、日志归档）
    - `≠ 2. Evidence Validity`（协议匹配、种子覆盖完整、指标有限，缺口直接阻断引用）
    - `≠ 3. Claim Support`（显式区分 Supporting 与 Contradicting，由人类确认主张范围）
- **Stage 3 · Draft, Audit & Isolated Release（浅杏虚线区 `#FFF0E9`）**：
  - 展示 `Author ↔ Critic` 弯曲回流示意 + `7 Deterministic Linters`（`char_limit`、`coverage`、`evidence_ref`、`anonymity`、`version_sync` 等）；
  - 右侧用**独立红色虚线围栏**包住 `Approve (One-use SHA-256)` → `Isolated Publisher (Dry-run payload / Live receipt)`，强调外部 Agent 永远接触不到发布凭证。

### 区块 5：双实战入口带（Interactive Studio + Noise2Same 公开实证）
采用 **58% / 42% 非对称双卡**，将静态叙事自然衔接至可操作体验：
- **左卡：Interactive Workflow Studio（`#studio`）**
  - 标题：`Try the full 8-node pipeline in your browser`
  - 展示 3 个可玩特性标签（`2 Real HITL Pauses`、`3 Fault Injections: FI-07/09/10`、`Live events.jsonl Stream`）+ 轻量手绘风格节点预览条；
  - 底部提供主按钮 **`▶ Open Interactive Studio`**（切入 `#studio` 完整交互工作台，保留 Sandbox Demo 与 Local Live Bridge 双模式）。
- **右卡：Public Evidence Audit — Noise2Same（`#evidence-audit`）**
  - 标题：`Audit claims against published NeurIPS 2020 numbers`
  - 清晰标注：**核验示意草稿（Illustrative Draft），非历史作者回复**；数据来源为 Noise2Same Table 3 公开数值与公开评审摘录；
  - 直接列出三条公开核验徽章：
    - `C1 · ImageNet` → **Supported** (`22.26 vs 8.62 dB`)
    - `C2 · All Table 3 conditions` → **Contradicted** (`BSD68: 27.95 vs 28.20 dB`)
    - `C3 · SIDD` → **Insufficient** (`Requested in Review 3, absent in table`)
  - 底部按钮 **`Inspect Evidence Audit →`**（进入 `#evidence-audit` 完整交互视图）。

### 区块 6：架构红线与 File-First 工作区（淡沙色虚线底栏 `#FAF5E9`）
呼应架构图最底部的 `Python Controller → File-first workspace`：
- 左侧呈现一个紧凑的 `.rebuttal/` 真实文件树卡片（`state/events.jsonl`、`protocols/`、`runs/`、`evidence/`、`drafts/`、`approvals/`）；
- 右侧列出 4 条工程不变量徽章：
  1. `Agent-Agnostic`：零内嵌 LLM SDK，外部 Agent 只是只读提议子进程；
  2. `Sole State Writer`：仅 Python `Controller` 持文件锁原子写入；
  3. `Replayable Ledger`：`events.jsonl` 只追加，快照损坏可一键重建；
  4. `Air-gapped Credentials`：审批票据绑定正文 Hash，改 1 个字即拒发。
- 下方保留可折叠 `<details>`：**Layer 0–5 Package Dependency Diagram**（复用现有 `ArchitectureSection.tsx`）。

### 区块 7：Quickstart、Roadmap 与 BibTeX 引用
- **Quickstart 终端卡**：复用深底 Mac 风格等宽终端窗，提供 4 个 Tab（`Offline Demo` / `Evidence Audit` / `Codex Rehearsal` / `Local Studio`），支持一键复制，明确注明不外发数据、不自动提交。
- **Roadmap（A → B → C）**：横向三段式轻进度带，明确标注状态：
  - `Phase A (Available)`：Rebuttal 审稿分流、实验锁定、证据审计、恢复与审批隔离；
  - `Phase B (Planned)`：MCP Adapter 与主动投稿前诊断；
  - `Phase C (Vision)`：通用 Research Harness。
- **BibTeX 引用卡**（`#cite`）：淡白卡片 + 细实线框 + 右上角一键 `Copy BibTeX` 按钮，直接复用根 `README.md` 的标准 `@software{rebuttalflow2026, ...}` 条目。
- **极简 Footer**：GitHub、Docs、License、贡献者致谢（`@Yodeesy` PR #1）、以及一句清晰的数据与安全声明（Sandbox 离线运行、Local Live 凭证仅本机内存处理）。

---

## 5. 数据诚实与工程约束（红线）

1. **三类信息严格分区标注**：
   - `examples/rebuttal_demo/` 数据（23 条虚构问题、`R1-Q01` 的 `82.3% / 73.7%`）必须标明 `Offline Simulation Fixture`；
   - `examples/public_evidence_audit/` 数据（Noise2Same Table 3 的 PSNR 数值与评审摘录）必须标明“审计示意草稿，非历史作者回复”，且保留论文与公开审稿链接；
   - 未实现能力（MCP Adapter、Phase B/C）必须标明 `Planned` / `Vision`，绝不写成已交付能力。
2. **零破坏核心架构与既有功能**：
   - 严禁修改 `src/rebuttalflow/` 的核心包与 Layer 0–5 依赖边界；
   - 严禁削弱 `website/bridge/server.py` 的 `127.0.0.1` 仅本机监听、内存用完即焚凭证、无 `submit --live` 等安全边界；
   - 保留现有 `#studio`（可兼容原 `#playground` 锚点）与 `#evidence-audit` 的完整交互功能，以及 `base: "./"` 对 GitHub Pages 子路径部署的支持。
3. **无外部运行时依赖泄露**：
   - 字体全部走系统字体 + `@fontsource` 本地打包，不请求 Google Fonts 或外部 CDN；
   - 保持现有 Playwright 测试“拒绝一切外部网络请求”的离线纯净度。

---

## 6. 视觉与工程验收标准

实施完成后必须同时满足以下两层验收：

### A. 工程门禁（自动化）
- `cd website && npm run typecheck` 通过（0 error）；
- `cd website && npm run build` 通过，且支持根路径与 `/RebuttalFlow/` 子路径预览；
- `cd website && npm run test:ui`（Playwright 覆盖 Project Page、Studio、Evidence Audit、`EN / 中文`、以及 `1440px / 1024px / 375px` 三档视口）零控制台错误、零横向溢出、零外部请求；
- 仓库根目录 `.venv/bin/pytest -q tests/unit/test_architecture_layers.py` 保持通过。

### B. Excalidraw 风格视觉门禁（截图复核）
- **缩略图测试**：缩小至 35% 浏览整页，依然能一眼辨认“标题 + 框架总图 → 反例对照 → 三色虚线机制区 → Studio/案例双入口 → Quickstart/BibTeX”的阅读层次；
- **灰阶测试**：整页去色后，通过虚实边框、字号层级、图标和文字标签仍能准确区分阶段、通过、暂停与阻断；
- **字体复核**：确认英文主标题、区块标题与机制短标在装有 Comic Sans MS 的设备上真实渲染该字形，未装设备平滑回退 Comic Neue，正文与代码字体层次分明；
- **文字密度测试**：任意区块内不存在超过 3 行的密集说明段，没有空洞的“三栏宣传图标大卡片”。
