# RebuttalFlow Project Page 开发 Prompt 套装

本文件提供 3 份可直接复制使用的提示词：

1. **[Prompt 1 · 主实施 Prompt](#prompt-1主实施-prompt升级-website-为-project-page--studio--case-study-一体站)**：直接交给 Codex / Claude Code / Antigravity 在当前仓库中落地完整的 Excalidraw 风格 Project Page。
2. **[Prompt 2 · 视觉审校与精修 Prompt](#prompt-2视觉审校与-excalidraw-风格精修-prompt)**：在首版完成后，基于 Playwright 实际截图做“压紧留白、去机械感、校准字体与对比度”的二轮精修。
3. **[Prompt 3 · 独立单页原型 Prompt（备选）](#prompt-3独立静态单页-project-page-原型-prompt备选)**：如果你想在不改动现有 `website/` 的前提下先快速生成一个独立静态 Project Page 原型，可使用此版。

---

## Prompt 1：主实施 Prompt（升级 `website/` 为 Project Page + Studio + Case Study 一体站）

> 直接复制下方代码块中的全文发给你的 Coding Agent：

````markdown
请你为 RebuttalFlow 实现一个高质量的科研 Project Page（项目主页），并将其与现有的交互工作台（Studio）和公开案例页整合在 `website/` 中。

### 一、先读仓库上下文（不要凭空假设）
在修改任何代码前，请先阅读以下文件：
1. `docs/project-page/README.md`（本次 Project Page 的完整设计方案、区块蓝图、Token 与验收标准）
2. `docs/development/website.md` 和 `website/README.md`（现有 Studio、Bridge 安全边界与部署规范）
3. `README.md` 和 `README.zh-CN.md`（项目双语权威文案、R1-Q01 反例数据与 BibTeX）
4. `website/src/App.tsx`、`website/src/styles/tokens.css`、`website/src/components/FigureIcon.tsx`、`website/src/components/FrameworkSection.tsx`、`website/src/data/fixture.json`、`website/src/data/audit-case.json`

### 二、视觉风格要求（严格对齐 `excalidraw-scientific-illustration` 风格）
整页要看起来像 `docs/assets/rebuttalflow-architecture.png` 这张科研手绘架构图的网页延伸，融合经典顶会 Project Page（如 Nerfies 的清晰学术头图与 BibTeX）和交互式科研文章（如 Distill.pub 的机制对比微件）：
- **白纸底 + 近黑墨字**：页面底色 `#FDFDFB`，正文和标题全部用近黑墨色 `#242522`（次级 `#49534D`），绝不做暗黑霓虹 SaaS、不做渐变玻璃拟态、不做大块彩色正文。
- **外虚内实分区语言**：高层机制分区使用与架构图一致的柔和浅底 + 同色细虚线边框（`1.5px dashed`，`18px` 圆角）：淡紫蓝 `#EEF0FA`、天蓝 `#E3F2FB`、薄荷绿 `#E5F4ED`、浅杏 `#FFF0E9`、淡沙 `#FAF5E9`；内部对象/产物卡片用纯白底 `#FFFFFF` + 细实线边框 + 轻硬边纸面微投影 `0 2px 0 rgba(41,56,45,0.06)`。独立红色虚线围栏仅用于 `Isolated Publisher` / 阻断拦截。
- **字体配对**：主标题、Section 标题、Stage 标题、机制节点与图标短标使用 `--figure-type`（优先系统原生 `"Comic Sans MS"`，回退站内已打包的 `"Comic Neue"`，中文回退 `"PingFang SC"`）；长句正文用 `--sans`（`Plus Jakarta Sans Variable`）；命令/哈希/JSON/BibTeX 用 `--mono`（`JetBrains Mono`）。禁止引入外部 Google Fonts / CDN，禁止分发系统字体文件。
- **手绘细节与图标复用**：Section 标题下方配一条克制的短手绘 SVG 下划线；直接复用 `website/src/assets/workflow-symbols.svg` 中的 14 个 Excalidraw 导出语义符号（`FigureIcon`），不堆砌无关的通用装饰图标。
- **高机制密度、低文字负担**：按机制重要性分配宽度（Stage 2 三层判断解耦最宽），不画三列等宽宣传卡片；每个说明段严格不超过 3 行，能用“产物片段 + 对比表 + 箭头 + 短标签”说清的就不写长段文字。所有状态（通过 / 人工门 / 反例阻断）必须满足“局部颜色 + 图标 + 文本”双重编码。

### 三、路由与页面结构要求
1. **三视图一体路由（零破坏现有能力）**：
   - 默认根视图（`/` 或无 hash / 项目页锚点）：展示完整的 **RebuttalFlow Project Page**；
   - `#studio`（同时兼容旧锚点 `#playground`）：切换到完整的 **Interactive Workflow Studio**（完整保留 Sandbox Demo、Local Live Bridge、2 个 HITL 门、3 种 Fault Injection 与 `events.jsonl` 流，且切回 Project Page 时不丢失 Studio 进度）；
   - `#evidence-audit`：完整保留 **Noise2Same 公开证据审计视图**。
2. **Project Page 的 8 个核心区块**（严格对照 `docs/project-page/README.md` 第 4 节，完整支持 `EN / 中文` 双语切换）：
   - **顶栏**：Brand + `v0.1`、清晰导航（Overview / Example / Mechanism / Studio / Case Study / Quickstart / Cite）、`EN / 中文` 切换、GitHub 链接；
   - **Academic Hero + Teaser**：居中主标题、定位副标题、元信息行、5 枚资源胶囊（主按钮 `▶ Interactive Studio`、`Noise2Same Case`、`GitHub`、`CLI Guide`、`BibTeX`）、淡紫蓝虚线装裱的 `rebuttalflow-architecture.png` 全幅框架图（点击支持灯箱/原图查看）+ 3 枚精炼读图导引；
   - **Why a Harness（反差对照带）**：Ad-hoc Coding Agent vs RebuttalFlow Harness 的 4 行紧凑对比；
   - **交互微件「One question, two very different answers」**：基于 `R1-Q01`（清晰标注 `Offline Simulation Fixture`），左侧呈现 Ordered（82.3% vs 74.9%）与 Unordered（73.7% vs 78.0%）排序反转表，右侧支持键盘与点击切换 `Draft v1` → `Critic Verdict: revise` → `Final v2 (E001 / C001)`，高亮差异句与引用关系；
   - **三阶段非对称机制展开**：天蓝 Stage 1（原话聚类 + 三条真实分叉）、薄荷绿 Stage 2（最宽，重点展开 Protocol Lock + `Execution ≠ Evidence ≠ Claim` 三层解耦 + Keep failed runs）、浅杏 Stage 3（Author ↔ Critic 回流 + 7 项 Linter + 独立红虚线 `Isolated Publisher`）；
   - **双实战入口带（58% / 42%）**：左卡预览并一键进入 `#studio`，右卡摘要 Noise2Same 表 3 三条公开判定（`C1 Supported` / `C2 Contradicted` / `C3 Insufficient`，明确注明审计示意草稿而非历史作者回复）并一键进入 `#evidence-audit`；
   - **File-First 架构不变量底栏（淡沙虚线区）**：`.rebuttal/` 文件树微视图 + 4 条核心不变量 + 可折叠 Layer 0–5 依赖图（复用 `ArchitectureSection`）；
   - **Quickstart + Roadmap (A→B→C) + BibTeX + Footer**：复用现有 Tab 终端卡与一键复制、清晰区分 Available 与 Planned、标准可一键复制 BibTeX 引用卡。

### 四、不可违背的红线
- **严禁修改 `src/rebuttalflow/`** 或 `website/bridge/server.py` 的安全边界；
- **严禁在静态站或 Sandbox 中渲染 OpenReview 凭证输入框或假凭证**；
- **数据诚实**：Fixture 数字、Noise2Same 公开表 3 数字、Planned 路线图三者严格区分标注，不得编造任何基准测试分数；
- 保持 `vite.config.ts` 的 `base: "./"` 兼容 GitHub Pages 子路径部署。

### 五、验证与交付
1. 同步更新 `website/tests/verify.mjs`（覆盖 Project Page 主视图、R1-Q01 交互微件切换、Studio 视图、Noise2Same 案例视图、`EN / 中文` 切换、以及 `1440px / 1024px / 375px` 三档视口的零报错、零横向溢出、零外部请求校验）；
2. 运行并通过：
   - `cd website && npm run typecheck`
   - `cd website && npm run build`
   - `cd website && npm run test:ui`（如环境有 Chrome 可配 `BROWSER_CHANNEL=chrome`）
   - 根目录 `.venv/bin/pytest -q tests/unit/test_architecture_layers.py`
3. 完成后汇报改动文件清单、验证命令结果，以及在 1440px / 375px 截图下观察到的视觉要点。
````

---

## Prompt 2：视觉审校与 Excalidraw 风格精修 Prompt

> 首版跑通后，让 Agent 用 Playwright 截出 `1440px` 全页图、`375px` 移动端图与关键交互区放大图，再发送此 Prompt 做二轮美学打磨：

````markdown
请你对当前 `website/` 生成的 RebuttalFlow Project Page 进行一次 **Excalidraw 科研图谱风格的视觉手术式精修**。

### 审校步骤
1. 先用 Playwright 对构建后的 `website/dist/` 截取：
   - `1440px` 桌面端完整整页（EN 与 中文各一张）
   - 首屏 Hero + Teaser 局部图
   - `One question, two very different answers` 微件与三阶段机制区局部图
   - `375px` 移动端整页图
2. 亲自打开每一张截图，对照 `docs/project-page/README.md` 与 `excalidraw-scientific-illustration` 风格标准逐项检查并修正：
   - **去空洞与去机械感**：是否存在某个卡片被强行拉高留下大片空白？是否存在等宽三列“模板化特色卡”？拿走一段说明文字后，如果读者依然能靠“图标 + 产物片段 + 箭头”读懂，请果断精简文字。
   - **视觉重量校准**：整页最抢眼的视觉重心必须是「Teaser 机制总图」「R1-Q01 反转对比微件」与「Stage 2 三层判断解耦」，不能被边框、阴影、巨大按钮或花哨徽章抢走焦点。
   - **外虚内实一致性**：检查所有高层阶段区是否统一使用柔和浅底 + 同色细虚线框，内部产物卡是否统一为近白底 + 细实线，是否混用了多余的模糊阴影或未定义色值。
   - **字体与中英文混排**：核查英文标题、阶段标与微件标签是否按预期生效 `Comic Sans MS` / `Comic Neue`，中文标题与英文数字/ID 混排是否存在基线错位、孤字断行或中英文切换后布局抖动。
   - **灰阶与双编码检查**：确认所有 Supported / Revise / Contradicted / Blocked 徽章在去色后依然可准确辨认。
3. 只做精准的 CSS 与组件排版修正，不破坏已有功能与交互逻辑；修完后重跑 `npm run typecheck`、`npm run build`、`npm run test:ui` 并重新截图复核，直到所有问题清零。
````

---

## Prompt 3：独立静态单页 Project Page 原型 Prompt（备选）

> 如果你暂时不想调整 `website/` 现有的 Studio 首页路由，只想先快速做出一个独立的静态 Project Page（例如挂在单独路径或独立目录预览），可用此精简版：

````markdown
请先阅读 `docs/project-page/README.md`、`README.md`、`docs/assets/rebuttalflow-architecture.png` 与 `website/src/assets/workflow-symbols.svg`。

请为 RebuttalFlow 构建一个独立、零外部 CDN 依赖、支持 `EN / 中文` 切换的静态科研 Project Page 原型（先征求我确认放置目录，例如 `website/project.html` 或独立 Vite 入口，不破坏现有 Studio 首页）。

视觉风格严格遵循 `excalidraw-scientific-illustration` 美学：
- 纸白画布 `#FDFDFB` + 近黑墨字 `#242522`；
- 五大柔和浅色虚线分区（淡紫蓝 `#EEF0FA`、天蓝 `#E3F2FB`、薄荷绿 `#E5F4ED`、浅杏 `#FFF0E9`、淡沙 `#FAF5E9`）搭配纯白细实线内卡与纸面微投影；
- 标题与机制短标使用 `Comic Sans MS`（无系统字体时回退本地 `Comic Neue`，中文回退 `PingFang SC`），正文用 `Plus Jakarta Sans`，代码与 BibTeX 用 `JetBrains Mono`；
- 直接复用 `rebuttalflow-architecture.png` 与 `workflow-symbols.svg` 中的手绘语义图标；
- 按 `docs/project-page/README.md` 实现：居中论文 Hero + 资源胶囊栏 + Teaser 框、Problem vs Harness 反差条、可交互的 `R1-Q01`（`Draft v1 / Critic / Final v2`）反转对比微件、非对称三阶段机制区、Studio 与 Noise2Same 双入口卡、File-first 不变量底栏、Quickstart 终端卡与一键复制 BibTeX。

所有数据严格遵守事实边界（Fixture 标注 `Offline Simulation Fixture`，Noise2Same 标注审计示意草稿，Planned 功能不写成已实现）。完成后在 1440px / 1024px / 375px 下验证排版并回报结果。
````
