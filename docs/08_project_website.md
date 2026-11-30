# 08. 项目交互式展示与工作流体验站规范（v2.0 · Interactive Workflow Studio）

> **目标目录：** `website/`（前端静态站 + 可选本地 Bridge `website/bridge/`）  
> **设计对标：** n8n、LangGraph Studio、Trigger.dev、Temporal、Linear  
> **核心升级（v2.0）：** 彻底摒弃静态学术白皮书风格，升级为 **Dark Studio 交互式节点工作流画布（Interactive Node-Graph Workflow Studio）**——访客打开网页即可上手“玩转”完整科研 Rebuttal 编排流程；同时支持连接本机 `127.0.0.1` Local Bridge，真实输入 OpenReview 论文网址与账号密码拉取审稿并驱动本地 RebuttalFlow 全流程可视化执行。

---

## 1. 为什么重构 & 核心体验目标

旧版 v1 网站过于偏向静态文档页，缺乏现代 Workflow 编排框架应有的视觉冲击力与可玩性。新版必须做到：

1. **第一屏即产品（Show, Don't Tell）**：打开页面首屏不是大段说明文字，而是简洁有力的定位标题 + **可直接点击运行的交互式 Workflow Studio 画布**。
2. **真正可玩的全流程体验**：
   - 访客可以输入（或一键填充示例）**OpenReview 论文链接、Email、Password**，点击 **`▶ Run Workflow`**；
   - 亲眼看到数据流脉冲沿着节点连线流动，实时点亮每个环节，在 **HITL 人工审批门** 真正暂停等待用户亲自点击「确认 / 放行」，在 **Author ↔ Critic 退修环** 看到脉冲回流与实时 Diff，还可以随时点击 **`⚡ Inject Fault`** 亲手触发安全拦截（如篡改 1 个字导致 Hash 校验拒发、Agent 偷改敏感路径被红灯拦下）。
3. **双模式无缝切换（公开演示安全 + 本地真跑可用）**：
   - **Mode A · Interactive Sandbox（默认，纯静态，适配 GitHub Pages / Vercel）**：零配置、零后端，基于 `examples/rebuttal_demo/` 真实轨迹数据运行完整交互式仿真（内置一键填表 Demo，明确提示 Sandbox 不发送任何密码）。
   - **Mode B · Local Live Bridge（`127.0.0.1` 本机模式）**：用户在本机启动轻量 Bridge 后，前端自动检测在线并允许切换至 `Local Live`；用户在网页输入真实 OpenReview Forum URL + Email + Password，**仅在本机内存中调用 `rebuttalflow` 只读爬取审稿意见**，并实时将本地 `events.jsonl` 与工作流状态流式推送到网页画布，驱动真实流程（支持在网页内交互审批并执行到 `submit --dry-run`）。

### 安全与事实红线（不可违背）

1. **凭证绝不离开本机、绝不落盘、绝不传给 Agent**：
   - Local Bridge 必须**强制仅监听 `127.0.0.1`**（拒绝非本机来源请求，严格校验 CORS origin 为本地端口）。
   - 用户输入的 OpenReview Email/Password 仅用于当次 `openreview-py` 只读拉取，拉取结束后立即销毁，**严禁写入 `.rebuttal/`、日志文件、环境变量或传递给 Claude Code / Codex 子进程**。
   - Web 端不提供一键 `submit --live` 无保护发布按钮，默认止步于 `submit --dry-run` 载荷预览与 Hash 校验。
2. **不破坏 Python 核心架构**：
   - 禁止修改 `src/rebuttalflow/` 的 Layer 0–5 依赖边界；`website/bridge/` 作为独立于核心包的外部薄适配层，仅通过 `rebuttalflow` 公开 CLI / Controller 接口交互。
3. **数据诚实**：Sandbox 模式的观测数字来自 `examples/rebuttal_demo/`，须清晰标注 `Offline Simulation Fixture`。

---

## 2. 视觉设计系统（Dark Interactive Workflow Studio）

对标 **n8n / LangGraph Studio / Linear / Trigger.dev** 的现代开发者工作台美学：深邃、通透、高对比、有纵深感、节点与数据流本身就是视觉主角。

### 2.1 色彩 Token（Dark-Mode First）

| Token | Value | 用途 |
| --- | --- | --- |
| `--bg-canvas` | `#090B10` | 主背景（深曜石黑，配合细微径向点阵 `radial-gradient` 蓝图网格） |
| `--bg-surface` | `#111622` | 节点卡片、面板、Bento 容器底色 |
| `--bg-elevated` | `#171E2E` | 悬浮态、弹出栏、选中节点底色 |
| `--border-subtle` | `rgba(255, 255, 255, 0.08)` | 1px 细腻暗色边框 |
| `--border-active` | `rgba(59, 130, 246, 0.55)` | 激活节点 / 焦点微光边框 |
| `--text-primary` | `#F1F5F9` | 主标题与高亮数据 |
| `--text-secondary` | `#94A3B8` | 正文与节点副标题 |
| `--text-muted` | `#64748B` | 时间戳、元数据与次要标签 |
| `--accent-blue` | `#3B82F6` | 主品牌强调色与运行中脉冲光晕 |
| `--accent-cyan` | `#06B6D4` | 数据流边线渐变终点（蓝 → 青流动感） |
| `--status-pass` | `#10B981` | 翡翠绿：`succeeded` / `validated` / `accept` |
| `--status-gate` | `#F59E0B` | 琥珀金：HITL 人工审批暂停门（带柔和呼吸光环） / `revise` |
| `--status-block` | `#EF4444` | 猩红：Guard 拦截 / Hash 冲突 / `Isolated Publisher` 红色安全围栏 |

### 2.2 字体与空间层次

- **标题与 UI**：`Plus Jakarta Sans`（或 `Space Grotesk` + `Inter`）搭配 `PingFang SC` 中文无衬线，彻底告别沉闷的旧式衬线文档感；使用 `text-wrap: balance` 杜绝中英文孤字断行。
- **代码 / 节点参数 / 哈希 / 日志**：`JetBrains Mono`。
- **光影与质感**：
  - 顶部背景仅在 Hero/Studio 区域后方加入一层极克制的深蓝/青色径向氛围光（subtle radial spotlight），增强画面层次而不刺眼；
  - 活跃节点外圈带柔和状态发光（`box-shadow`），连线支持流动虚线动画（尊重 `prefers-reduced-motion`）。

### 2.3 双语支持

- 默认 **English**，顶栏提供丝滑的 **`EN / 中文`** 切换，所有按钮、节点标题、说明与 Bento 卡片完整双语化。

---

## 3. 页面信息架构与核心交互设计

整个页面大幅压缩纯文字篇幅，以 **「可玩画布为核心 + Bento 能力卡片 + 一键上手」** 的现代架构组织：

### 区块 1：极简浮动顶栏（Glass Sticky Navbar）
- 左侧：`RebuttalFlow` 发光图标 + 字标 + `v0.1` 徽章。
- 中间：精简导航 `Playground`、`Guardrails`、`Architecture`、`Quickstart`。
- 右侧：当前连接状态指示灯（`● Sandbox` 或 `● Local Live`）、`EN / 中文` 切换、`GitHub` 按钮。

### 区块 2：紧凑 Hero + 一体化 Interactive Workflow Studio（首屏核心）

Hero 精简为 3 行高冲击力文案（不超过 180px 高），紧接着直接展开占满视口主体的 **Interactive Workflow Studio**：

#### A. 顶部控制台（Launch & Credentials Bar）
- **模式切换胶囊**：`Sandbox Demo`（免密试玩，默认） | `Local Live (127.0.0.1)`（检测到本地 Bridge 在线时亮绿可用；离线时点击弹出 1 行启动命令 `python website/bridge/server.py`）。
- **直观输入条**：
  - `Forum URL` 输入框（placeholder: `https://openreview.net/forum?id=4HnBl3JKLK`，右侧带 `Load Demo` 快捷按钮）
  - `OpenReview Email` 输入框
  - `Password` 密码框（带锁图标提示：`Local memory only · Never sent to agents`；Sandbox 模式下可选填或一键用 Demo 凭证占位）
- **控制按钮组**：
  - 主按钮：**`▶ Run Workflow`**（运行中变为 `⏸ Running...`）
  - 故障注入下拉/开关：**`⚡ Fault Injection`**（可选：`None (Normal)` / `FI-09 Tamper After Approval` / `FI-07 Edit Sensitive Path` / `FI-10 Leak Credentials`）
  - **`↺ Reset`**

#### B. 左侧/主体：交互式节点工作流画布（Node-Graph Canvas）
推荐采用 **`@xyflow/react`（React Flow）** 构建可缩放、可点击、带流动动画连线的自定义节点图（在移动端自动降级为可点击纵向节点流水线，零横向溢出）：

8 个清晰编排节点，直观展现 **Outer Loop + Inner Loop + HITL Gates + Air-gapped Publisher**：

1. **`01 · OpenReview Sync`**：输入 Forum URL，爬取原始 JSON 快照与 Invitation，吐出 3 位审稿人 / 23 条问题计数。
2. **`02 · Agent: Triage`**：标注外部 Worker（`Codex / Claude Code`），输出带原文引用的原子 Issue 与聚类。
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

### 区块 3：核心能力 Bento Grid（4–6 张高质感暗色功能卡）
替代原先干瘪的纯文字段落，用非对称现代 Bento Grid 展示 RebuttalFlow 的核心护城河：
- **大卡 1：Agent-Agnostic Orchestration**（Claude Code / Codex / Mock / Manual 统一子进程派发，0 内嵌 LLM SDK）
- **大卡 2：Three Decoupled Judgments**（可视化 `Execution ≠ Evidence ≠ Claim` 三级闸门卡片）
- **中卡 3：Layer 0–5 AST-Enforced Architecture**（精致暗色发光 SVG 分层图，带方向箭头、`adapters → models` 直连线与红色隔离 `publisher/`）
- **中卡 4：Crash-Proof File-First Kernel**（`events.jsonl` + `filelock` + `fsync` + `os.replace`，一键 `state rebuild`）

### 区块 4：Quickstart（一体化终端卡片） & Roadmap（A → B → C）
- **Quickstart**：单块精致 Mac 风格终端窗（顶部 Tab 切换 `Offline Demo` / `Codex Rehearsal` / `Local Web Studio` / `OpenReview CLI`），统一等宽、一键复制。
- **Roadmap**：三阶段横向/纵向进度条（`A · Phase 0–4 Implemented` → `B · Phase 5 Proactive Diagnosis` → `C · Phase 6 General Harness`），每阶段附 1 行精炼能力说明。

### 区块 5：极简 Footer
包含 GitHub / Docs 入口、安全声明（凭证仅本机内存处理）与离线演示声明。

---

## 4. 本地真跑 Bridge 规范（`website/bridge/`）

为满足「在网页里输入自己的 OpenReview Email、Password 和文章 URL 真实爬取并跑完流程」的需求，新增极简本机桥接服务 `website/bridge/server.py`（仅用 Python 标准库或轻量依赖，不修改 `src/rebuttalflow/`）：

```text
website/
├── bridge/
│   ├── server.py           # 仅监听 127.0.0.1:8765 的本地 HTTP + SSE 桥接服务
│   └── README.md           # 本地启动说明与安全边界说明
├── src/
│   ├── components/
│   │   ├── studio/         # WorkflowStudio、自定义 React Flow 节点、LaunchBar、NodeInspector、EventConsole
│   │   ├── BentoSection.tsx
│   │   ├── QuickstartCard.tsx
│   │   ├── RoadmapSection.tsx
│   │   └── Navbar.tsx / Footer.tsx
│   ├── data/
│   │   ├── site.ts
│   │   ├── i18n.ts
│   │   ├── fixture.json    # 来自 examples/rebuttal_demo/ 的真实演练数据
│   │   └── engine.ts       # Sandbox 前端确定性状态机 + Local Bridge API 客户端
│   └── styles/
│       ├── tokens.css
│       └── global.css
```

### Local Bridge 最小 API 契约（`127.0.0.1:8765`）

| Endpoint | 方法 | 职责与安全要求 |
| --- | --- | --- |
| `/api/health` | `GET` | 返回 `{ok: true, mode: "local_bridge", openreview_installed: bool, codex_available: bool}` |
| `/api/sessions` | `POST` | 在用户指定的本地工作目录（默认新临时目录）初始化 `.rebuttal/`，返回 `session_id` |
| `/api/sessions/{id}/sync` | `POST` | 接收 `{forum_url, email, password, review_invitation?}`，**仅在内存中**调用 `rebuttalflow` 只读 OpenReview 同步，同步完立即清空局部密码变量，返回快照摘要与脱敏后的审稿列表（若未安装 `openreview-py` 或认证失败，返回清晰错误与安装指引） |
| `/api/sessions/{id}/step` | `POST` | 执行受控工作流动作：`triage`、`confirm_issues`、`plan_and_run`、`review_drafts`、`audit`、`approve_dry_run`（全部委托给 `rebuttalflow` Controller / CLI；**禁止暴露 `submit --live`**） |
| `/api/sessions/{id}/events` | `GET` | `text/event-stream`（SSE）实时流式推送当前会话的 `events.jsonl` 与节点状态变化 |

---

## 5. 验收标准与质量门禁

1. **前端构建与类型门禁**：在 `website/` 内执行 `npm install`、`npm run typecheck`、`npm run build` 全部 `0` 报错，且 `vite.config.ts` 保持 `base: "./"` 支持 GitHub Pages 静态部署。
2. **Sandbox 完整可玩验收**（离线、无 Bridge 时）：
   - 点击 `Load Demo` → `▶ Run Workflow` → 自动执行到 **HITL Gate 1** 真实暂停 → 用户点击确认后继续跑完 Protocol Lock / Evidence / Author↔Critic 退修回流 / Audit → 停在 **HITL Gate 2** → 点击 `Tamper 1 Char (FI-09)` 验证红灯拒发，再重置点击 `Sign & Dry-Run` 验证成功生成载荷。
   - 测试 3 种 Fault Injection 开关（`FI-09`、`FI-07`、`FI-10`）均能在画布与日志台中直观体现拦截效果。
   - 桌面端（1440px）、笔记本（1024px）、移动端（375px）与 `EN / 中文` 切换均零控制台错误、零横向溢出、零文字重叠或孤字断行。
3. **Local Bridge 安全与功能单测**：
   - 编写针对 `website/bridge/server.py` 的本地单元测试（使用 Mock OpenReview 客户端）：验证仅绑定 `127.0.0.1`、验证同步请求后密码绝不出现在任何落盘文件（`config.yaml` / `events.jsonl` / `raw_reviews/`）或日志中、验证 SSE 事件流与 `dry-run` 正常返回且不存在 live publish 路径。
4. **Python 核心零回归**：根目录运行 `.venv/bin/pytest -q tests/unit/test_architecture_layers.py` 通过，确认未触碰 `src/rebuttalflow/`。
5. **Git 提交规范**：在当前网站分支 `codex/project-website` 上，先单独提交本规范更新（或干净合并），再将前端重构与本地 Bridge 打成 **1 个干净的本地提交**（不推送远端）。
