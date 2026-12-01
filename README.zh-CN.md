<h1 align="center"><img src="docs/assets/readme-cover.svg" width="100%" alt="RebuttalFlow"></h1>

<p align="center"><strong>回复里的每个结论，都能找到来处。</strong><br>
把审稿意见拆成问题，为回复附上证据，最后由作者决定提交哪一版。</p>

<p align="center">
  <a href="https://zhoujun-ye.github.io/RebuttalFlow/"><strong>项目主页 ↗</strong></a> ·
  <a href="#快速开始">离线演练</a> ·
  <a href="docs/cli-guide.md">CLI 指南</a> ·
  <a href="README.md" lang="en">English</a>
</p>

## 🧭 工作原理

1. **读准问题。** 保留评审原话，再决定怎么答：引用论文就能澄清，还是需要修改表述、补做实验？
2. **核对证据。** 实验前锁定协议，成功和失败的运行都归档。跑通不代表结论成立，还要核对测量结果，并由人确认它们支持什么。
3. **审定回复。** Author 起草，Critic 查漏答和过度概括。审校通过的草稿仍留在本地；正式提交需要有效渠道，以及作者对这版内容的单独批准。

[![完整工作流：已确认的问题分流到澄清、改写或实验；经校验的证据进入回复，发布前由人审批。](docs/assets/rebuttalflow-architecture.png)](docs/assets/rebuttalflow-architecture.png)

**外部 Agent 提方案，控制器记账。** RebuttalFlow 不内嵌大模型。协议、运行记录、草稿和审批都在 `.rebuttal/` 中；发生中断时，Python Controller 可以从只追加的日志重建状态。[系统架构](docs/development/architecture.md) · [状态模型](docs/development/data-models-and-state.md)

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

打开 `$DEMO/deliverables/` 即可查看回复和对应证据。不安装也可以[直接读一封定稿](examples/rebuttal_demo/reference/R1-final.md)。[完整演练 →](examples/rebuttal_demo/README.md)

## 🛠 按用途选择入口

| 我想…… | 从这里开始 |
| --- | --- |
| 不安装，先体验 | [在线交互工作台](https://zhoujun-ye.github.io/RebuttalFlow/#studio) · [在本机启动工作台](website/bridge/README.md) |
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
