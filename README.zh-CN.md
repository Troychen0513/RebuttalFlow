<h1 align="center"><img src="website/public/mark.svg" width="38" height="38" alt=""> RebuttalFlow</h1>

<p align="center"><strong>从审稿人的追问，到有据可查的回复。</strong><br>
面向论文 rebuttal 的外部工作流框架：把审稿意见和对应的论文段落、实验记录、回复草稿连起来。</p>

<p align="center">
  <a href="https://zhoujun-ye.github.io/RebuttalFlow/"><strong>交互工作台 ↗</strong></a> ·
  <a href="#快速开始">离线演练</a> ·
  <a href="docs/cli-guide.md">CLI 指南</a> ·
  <a href="README.md" lang="en">English</a>
</p>

[![工作流图：审稿问题分流到澄清、改写或实验；证据和审校意见进入回复，发布前另需人工审批。](docs/assets/rebuttalflow-architecture.png)](docs/assets/rebuttalflow-architecture.png)

## 🔍 为什么这份初稿被退回？

在离线演练里，评审问：**如果顺序无关，分桶偏置还比连续偏置好吗？** 初稿只报告了有序条件。负责审校的 Critic 要求作者补上被跳过的对照：

| 模拟准确率 | 分桶偏置 | 连续偏置 |
| :--- | ---: | ---: |
| 有序样本对 | **82.3%** | 74.9% |
| 无序样本对 | 73.7% | **78.0%** |

换成无序样本，两种方法的排名就反了。[最终回复](examples/rebuttal_demo/reference/R1-final.md)分别报告两组结果，并标出证据编号 `E001` 和主张编号 `C001`；[审校记录](examples/rebuttal_demo/reference/critiques.json)保留了退修理由。这些数字来自演练，不是论文实验结果。

## 🧭 工作原理

1. **先判断问题需要什么。** 保留评审原话和来源 ID，人工确认后再分流：概念不清就引用原文，表述有误就定位修改，缺少对照才安排实验。相似问题可以共享一个实验，但仍分别作答。
2. **把「跑通」和「能证明什么」分开。** 先锁定指标、种子和预算，再到独立 Git 工作树运行；失败也归档。即使进程正常退出，缺失种子或指标不是有限值，结果仍不能引用。证据通过校验后，再由人确认它支持哪项主张。
3. **审校回复，不替作者发布。** Author 起草，Critic 检查漏答和过度概括。审校通过后进入自动检查和本地预览；正式提交还需要有效的提交渠道，以及绑定本次内容哈希的一次性人工审批。

外部 Agent 只提方案，**只有 Python Controller 能写入工作流状态**。框架不内嵌大模型运行时。实验协议、运行记录和草稿都能在 `.rebuttal/` 中查阅；状态快照可从只追加的事件日志重建。[系统架构](docs/development/architecture.md) · [状态模型](docs/development/data-models-and-state.md)

<a name="快速开始"></a>

## ▶️ 快速开始

在 macOS 或 Linux 上准备好 **Python 3.11+** 和 **Git**，从仓库根目录运行：

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .

DEMO="$(mktemp -d)"
python examples/rebuttal_demo/run.py --output "$DEMO"
```

安装后即可完全离线运行。Agent 由脚本模拟，不需要 API Key、GPU、TeX 或 OpenReview 账号，**不会发帖**。

| 打开 `$DEMO/deliverables/` 下的文件 | 可以核对什么 |
| --- | --- |
| `R1-v1.md` 和 `R1-final.md` | 对照上面 R1-Q01 的初稿和定稿，看作者具体改了哪一句。 |
| `verification.json` | 从审稿问题一路追到任务、运行和证据编号。 |
| `R1-dry-run.json` | 查看准备提交的回复载荷，不执行提交。 |

[完整演练 →](examples/rebuttal_demo/README.md) &nbsp; 23 个虚构问题 · 10 个锁定协议 · 3 份模拟提交载荷

## 🛠 按用途选择入口

| 我想…… | 从这里开始 |
| --- | --- |
| 不安装，先体验 | [在线交互工作台](https://zhoujun-ye.github.io/RebuttalFlow/) · [在本机启动工作台](website/bridge/README.md) |
| 用已有结果检查回复 | [公开证据审计案例](examples/public_evidence_audit/README.md)：不用调用模型，就能看到一项有支持的主张、一个反例和一组缺失的对照。 |
| 接入外部 Agent 演练 | [Agent 演练指南](docs/cli-guide.md#run-an-external-agent-rehearsal)：选择 CLI 适配器，最后检查模拟提交载荷。 |
| 回复自己的 OpenReview 评审 | [作者工作流](docs/cli-guide.md#respond-to-an-author-visible-openreview-forum)：核对摘录并同意分享后才发给 Agent。只提议实验、不执行，终点是本地提交预检。 |

<a name="演进路线图"></a>

## 📍 项目进展

**已实现：** 审稿分流、实验执行、证据检查、可恢复工作流、审批与发布控制。**规划中：** MCP 适配器。离线验收使用测试样例和模拟传输，dry-run 不是 OpenReview 的真实提交回执。[实施路线图 →](docs/development/implementation-roadmap.md)

[开发指南](docs/README.md) · [项目约束](AGENTS.md) · [验证与故障测试](docs/development/verification-and-testing.md) · [工作台开发](website/README.md) · [MIT 许可证](LICENSE)

**贡献者：** [@Yodeesy](https://github.com/Yodeesy) 在 [PR #1](https://github.com/Zhoujun-Ye/RebuttalFlow/pull/1) 中修复了工程重试后的证据校验、停止请求轮询、Agent 输入传递和匿名评审称谓误报。

<details>
<summary><strong>引用 RebuttalFlow（BibTeX）</strong></summary>

```bibtex
@software{rebuttalflow2026,
  title  = {RebuttalFlow: An External Research Workflow Orchestration Framework},
  author = {Zhoujun Ye},
  year   = {2026},
  url    = {https://github.com/Zhoujun-Ye/RebuttalFlow}
}
```

</details>
