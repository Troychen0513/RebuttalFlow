# 交互式工作台：网站与部署规范

> 历史展示站（v0.1/v0.2）：下文旧版流程不属于 v0.3 运行契约。当前本机工作台请运行 `rebuttal ui`；旧版真实工作流桥接器已移除。

> **目标目录：** `website/`（前端静态站 + 可选本地 Bridge `website/bridge/`）  
> **设计对标：** n8n、LangGraph Studio、Trigger.dev、Temporal、Linear  
> **当前设计：** 与论文框架图共用图标和配色的浅色交互工作台。公开站在浏览器内演练；只有本机 Bridge 提供只读同步和审批预演。

---

## 1. 为什么重构 & 核心体验目标

旧版 v1 网站过于偏向静态文档页，缺乏现代 Workflow 编排框架应有的视觉冲击力与可玩性。新版必须做到：

1. **区分了解与操作**：根路径先展示科研项目主页与完整框架图；`#studio`（兼容 `#playground`）直达可运行的画布。
2. **真正可玩的全流程体验**：
   - 沙盒可一键载入演练论坛链接后运行；凭证框仅供连接本机 Bridge 的 Local Live 使用。
   - 亲眼看到数据流脉冲沿着节点连线流动，实时点亮每个环节，在 **HITL 人工审批门** 真正暂停等待用户亲自点击「确认 / 放行」，在 **Author ↔ Critic 退修环** 看到脉冲回流与实时 Diff，还可以随时点击 **`⚡ Inject Fault`** 亲手触发安全拦截（如篡改 1 个字导致 Hash 校验拒发、Agent 偷改敏感路径被红灯拦下）。
3. **双模式无缝切换（公开演示安全 + 本地真跑可用）**：
   - **Mode A · Interactive Sandbox（默认，纯静态，适配 GitHub Pages / Vercel）**：零配置、零后端，基于 `examples/rebuttal_demo/` 真实轨迹数据运行完整交互式仿真（内置一键填表 Demo，明确提示 Sandbox 不发送任何密码）。
   - **Mode B · Local Live Bridge（`127.0.0.1` 本机模式）**：用户在本机启动轻量 Bridge 后，前端自动检测在线并允许切换至 `Local Live`；用户在网页输入真实 OpenReview Forum URL + Email + Password，**仅在本机内存中调用 `rebuttalflow` 只读爬取审稿意见**，并实时将本地 `events.jsonl` 与工作流状态流式推送到网页画布，驱动真实流程（支持在网页内交互审批并执行到 `submit --dry-run`）。

### 安全与事实红线（不可违背）

1. **凭证绝不离开本机、绝不落盘、绝不传给 Agent**：
   - Local Bridge 必须**强制仅监听 `127.0.0.1`**（拒绝非本机来源请求，严格校验 CORS origin 为本地端口）。
   - 用户输入的 OpenReview Email/Password 仅用于当次 `openreview-py` 只读拉取，拉取结束后立即销毁，**严禁写入 `.rebuttal/`、日志文件、环境变量或传递给 Claude Code / Codex 子进程**。
   - Web 端不提供一键 `submit --live` 无保护发布按钮，默认止步于 `submit --dry-run` 载荷预览与 Hash 校验。
   - Local Bridge 启动时由可信终端选择 `--agent codex` 或 `--agent claude`。每个会话锁定该 Agent，网页在发送审稿摘录前显示接收方，浏览器请求不能更改 Agent。
2. **不破坏 Python 核心架构**：
   - 禁止修改 `src/rebuttalflow/` 的 Layer 0–5 依赖边界；`website/bridge/` 作为独立于核心包的外部薄适配层，仅通过 `rebuttalflow` 公开 CLI / Controller 接口交互。
3. **数据诚实**：Sandbox 模式的观测数字来自 `examples/rebuttal_demo/`，须清晰标注 `Offline Simulation Fixture`。

---

## 2. 视觉设计系统

- **阶段与状态分开编码**：蓝色虚线框表示审稿与分流，薄荷绿表示实验与验证，蜜桃色表示撰写与审计；阶段始终有字母和标题。审批、拦截与完成另外使用图标、文字和边框，不依赖颜色区分。
- **图形优先**：节点沿用[论文框架图](../assets/rebuttalflow-architecture.png)的语义图标，搭配短动词或工件名。分流画出条件与去向，修订画出回路；不要用长文描述箭头，也不要把实验数字作为装饰。
- **字体与层次**：标题、阶段和节点名优先使用本机 Comic Sans MS；无此字体时使用站内打包的 Comic Neue，中文回退苹方或系统无衬线。日志、哈希与代码使用等宽字体。白底近黑正文，只有终端用深底。色值及字体回退链以 [tokens.css](../../website/src/styles/tokens.css) 为准。
- **响应式与双语**：桌面画布支持平移、缩放、点击检查；手机按运行顺序纵排三个阶段。两种布局共享节点内容和审批状态，支持键盘、减少动态效果及 EN / 中文切换。

## 3. 页面信息架构与核心交互设计

首页放置框架总图、机制对照、真实模型运行选段、工作台、文件不变量、快速开始、路线图及引用。选段展示虚构评审的分流、锁定协议和实际产物，明确不属于论文结果，也不等于已投稿；它与工作台的脚本演练分开。顶栏保留一个「公开案例」入口，Noise2Same 的数据与判定只在独立案例页展示。

`#showcase` 的四步属于同一张图：从审稿原话追到协议、实测结果和逐题回复。README 的中英文 PNG 均截取整张图，默认显示 R1-Q01 的完整回答。网页保留四个可键盘切换的问题；英文逐字读取已登记的 `src/data/showcase-r1.txt`（相对于 `website/`），中文标明译文。四个色带各自随内容收高，不让短区块为了对齐长区块而在底部留白。

### 区块 1：顶栏
保留项目标识、概览 / 机制 / 工作台 / 公开案例 / 快速开始 / 引用导航，以及语言切换和 GitHub 入口。连接状态仅在工作台显示。

### 区块 2：紧凑 Hero + 一体化 Interactive Workflow Studio（首屏核心）

工作台视图的简介链接回主页的框架图与 Quickstart。首次进入时挂载工作台，切至其他视图不重置运行或人工勾选状态。

#### A. 顶部控制台（Launch & Credentials Bar）
- **模式切换胶囊**：`Sandbox Demo`（免密试玩，默认） | `Local Live (127.0.0.1)`（检测到本地 Bridge 在线时亮绿可用；离线时点击弹出 1 行启动命令 `python website/bridge/server.py`）。
- **直观输入条**：
  - `Forum URL` 输入框（placeholder: `https://openreview.net/forum?id=YOUR_FORUM_ID`；仅沙盒显示 `Load Demo` 快捷按钮）
  - 仅在已连接本机 Bridge 且启用 `Local Live` 时渲染 `OpenReview Email` 和 `Password`；离开本地实跑时清空，沙盒不渲染凭证框或填充演示凭证。
- **控制按钮组**：
  - 主按钮：**`▶ Run Workflow`**（运行中变为 `⏸ Running...`）
  - 故障注入下拉/开关：**`⚡ Fault Injection`**（可选：`None (Normal)` / `FI-09 Tamper After Approval` / `FI-07 Edit Sensitive Path` / `FI-10 Leak Credentials`）
  - **`↺ Reset`**

#### B. 左侧/主体：交互式节点工作流画布（Node-Graph Canvas）
推荐采用 **`@xyflow/react`（React Flow）** 构建可缩放、可点击、带流动动画连线的自定义节点图（在移动端自动降级为可点击纵向节点流水线，零横向溢出）：

8 个清晰编排节点，直观展现 **Outer Loop + Inner Loop + HITL Gates + Air-gapped Publisher**：

1. **`01 · OpenReview Sync`**：输入 Forum URL，爬取原始 JSON 快照与 Invitation，吐出 3 位审稿人 / 23 条问题计数。
2. **`02 · Agent: Triage`**：外部 Agent 拆分问题，保留引文和来源。检查器画出澄清、修稿、实验三条路径，并单独标明示例的实际路径。
3. **`⏸ HITL Gate 1 · Confirm Triage`**（琥珀色高亮门节点）：
   - 运行到这里时**工作流真实暂停！**
   - 右侧 Inspector 弹出可勾选的 Issue 列表，用户亲自点 **`✓ Confirm & Resume`** 后脉冲才继续向下流动！
4. **`03 · Protocol Lock & Worktree`**：计算 `protocol_hash`，创建独立 Git Worktree（若开启 `FI-07` 故障注入，此处触发红色 **`Guard Blocked`** 动画并停在 `needs_human_review`）。
5. **`04 · Experiment Runner & Evidence`**：展示 10 个锁定实验进度条与实测对比迷你柱状/折线图（直观高亮正向 `82.3%` 与**负面反例 `73.7% vs 78.0%`**，标明 `Execution ≠ Evidence ≠ Claim`）。
6. **`05 · Author ↔ Critic Loop`**（双向闭环节点！）：
   - 先流向 `Author v1` → `Critic`（第一轮节点亮琥珀 `verdict: revise`）→ **脉冲沿弯曲回流边返回 `Author v2`** → 再次流向 `Critic` 亮绿 `verdict: accept`！
7. **`06 · Deterministic Audit`**：7 项确定性 Linter 逐项亮绿灯（`char_limit`、`coverage`、`evidence_ref`、`anonymity`、`version_sync`）。
8. **`⏸ HITL Gate 2 & Isolated Publisher`**（独立红色虚线安全围栏框）：
   - 工作流再次暂停等待人类签发 Hash 审批；
   - 用户点击 **`✓ Sign Approval & Dry-Run`** 生成绑定 `content_hash` 的 `submit --dry-run` 载荷；或者点击旁边的 **`✎ Tamper 1 Char (FI-09)`**，亲眼看到 `content_hash` 立刻变红、Publisher 硬拒发、状态回退 `drafted`！

#### C. 右侧联动面板：Live Node Inspector & Execution Log
- **上半区（Node Inspector）**：点击画布上任意节点（或随执行自动聚焦当前节点），实时呈现该节点的丰富卡片内容：
  - Review 原文隔离框（`UNTRUSTED_REVIEW_DATA`）
  - 交互式 Issue 勾选确认表单（HITL Gate 1）
  - Protocol YAML + `protocol_hash` 锁
  - 迷你可视化对比图表 + Evidence 指标表（支持切换 `R1-Q01` / `R2-Q02` / `R3-Q02`）
  - **Syntax-highlighted v1 → v2 Diff 视图** + Critic JSON 反馈
  - Dry-run OpenReview JSON Payload 预览 + 审批/篡改测试按钮（HITL Gate 2）
- **下半区（Live `events.jsonl` Terminal Stream）**：暗黑终端风格，随着流程推进实时滚动追加真实格式的事件流（带时间戳、actor、状态转移、SHA-256），让“可审计、可重建”肉眼可见！

### 独立页面：已有证据审计与公开案例

顶栏「案例」打开独立的 `#evidence-audit` 视图，可直接分享或刷新，不需要静态托管重写路径。页面展示 Noise2Same 公开案例：用可键盘操作的主张切换查看支持、反例或证据不足，默认打开 BSD68 反例所在的主张。数值、判定与审稿原文来自 CLI 审计的静态 JSON 快照，并链接论文和公开评审。浏览器只读展示，明确区分演示草稿和历史作者回复，不接收用户文件；复制命令可在本地复跑。返回演练场不重置当前进度。

### 区块 3：框架图与依赖边界
使用与项目 README 相同的框架图，可打开原尺寸查看。旁注只强调三个边界：Agent 提案与 Controller 写入分离、三个独立判断、从事件日志重建状态。需要实现细节时再展开 Layer 0–5 的软件包依赖图。

### 区块 4：Quickstart（一体化终端卡片） & Roadmap（A → B → C）
- **Quickstart**：单块精致 Mac 风格终端窗（顶部 Tab 切换 `Offline Demo` / `Codex Rehearsal` / `Local Web Studio` / `OpenReview CLI`），统一等宽、一键复制。
- **Roadmap**：三阶段横向/纵向进度条（`A · Phase 0–4 Implemented` → `B · Phase 5 Proactive Diagnosis` → `C · Phase 6 General Harness`），每阶段附 1 行精炼能力说明。

### 区块 6：极简 Footer
包含 GitHub / Docs 入口、安全声明（凭证仅本机内存处理）与离线演示声明。

---

## 4. 本地真跑 Bridge 规范（`website/bridge/`）

为满足「在网页里输入自己的 OpenReview Email、Password 和文章 URL 真实爬取并跑完流程」的需求，新增极简本机桥接服务 `website/bridge/server.py`（仅用 Python 标准库或轻量依赖，不修改 `src/rebuttalflow/`）：

实现入口：[本地桥接与安全边界](../../website/bridge/README.md)、[交互工作台](../../website/src/components/studio/)、[演练状态机](../../website/src/data/engine.ts)。

### Local Bridge 最小 API 契约（`127.0.0.1:8765`）

| Endpoint | 方法 | 职责与安全要求 |
| --- | --- | --- |
| `/api/health` | `GET` | 返回桥接模式、OpenReview SDK 是否安装、当前 `adapter` 和 `agent_available`（只检查 CLI 是否在 PATH）；兼容字段 `codex_available` 仍保留 |
| `/api/sessions` | `POST` | 只接受 `forum_url`；在 Bridge 配置的本机父目录下为会话创建私有工作区，返回 `session_id` 及锁定的 Agent 显示名 |
| `/api/sessions/{id}/sync` | `POST` | 接收 `{forum_url, email, password, review_invitation?}`，**仅在内存中**调用 `rebuttalflow` 只读 OpenReview 同步，同步完立即清空局部密码变量，返回快照摘要与脱敏后的审稿列表（若未安装 `openreview-py` 或认证失败，返回清晰错误与安装指引） |
| `/api/sessions/{id}/step` | `POST` | 执行当前会话允许的动作；`plan_and_run` 在此入口只推进实验设计与回复，不运行实验。允许核对路由和预检（`confirm_routes`、`approve_dry_run`），**不暴露 `submit --live`** |
| `/api/sessions/{id}/events` | `GET` | `text/event-stream`（SSE）仅推送当前会话从 `events.jsonl` 提取的状态变化元数据，不推送原始事件载荷 |

---

## 5. 验收标准与质量门禁

1. **前端构建与类型门禁**：在 `website/` 内执行 `npm install`、`npm run typecheck`、`npm run build` 全部 `0` 报错，且 `vite.config.ts` 保持 `base: "./"` 支持 GitHub Pages 静态部署。
2. **Sandbox 完整可玩验收**（离线、无 Bridge 时）：
   - 点击 `Load Demo` → `▶ Run Workflow` → 自动执行到 **HITL Gate 1** 真实暂停 → 用户点击确认后继续跑完 Protocol Lock / Evidence / Author↔Critic 退修回流 / Audit → 停在 **HITL Gate 2** → 点击 `Tamper 1 Char (FI-09)` 验证红灯拒发，再重置点击 `Sign & Dry-Run` 验证成功生成载荷。
   - 测试 3 种 Fault Injection 开关（`FI-09`、`FI-07`、`FI-10`）均能在画布与日志台中直观体现拦截效果。
   - 首页不展示工作台的脚本演练结果或 Noise2Same 审计结果；案例页明确区分示意草稿与历史回复。案例链接、直达链接、刷新及返回可用，返回不重置已载入的沙盒。默认沙盒、载入示例后以及在静态站点击 `Local Live` 时均不渲染凭证字段；本地 Bridge 模式切换时验证字段显示、移除与清空。
   - 桌面端（1440px）、笔记本（1024px）、移动端（375px）与 `EN / 中文` 切换均零控制台错误、零横向溢出、零文字重叠或孤字断行。
3. **Local Bridge 安全与功能单测**：
   - 编写针对 `website/bridge/server.py` 的本地单元测试（使用 Mock OpenReview 客户端）：验证仅绑定 `127.0.0.1`、验证同步请求后密码绝不出现在任何落盘文件（`config.yaml` / `events.jsonl` / `raw_reviews/`）或日志中、验证 SSE 事件流与 `dry-run` 正常返回且不存在 live publish 路径。
4. **Python 核心零回归**：根目录运行 `.venv/bin/pytest -q tests/unit/test_architecture_layers.py` 通过，确认未触碰 `src/rebuttalflow/`。
5. **公开部署边界**：只发布 `website/dist/` 的静态资源；本机 Bridge、凭据和私有工作区不进入 Pages。发布步骤见 [网站 README](../../website/README.md)。
