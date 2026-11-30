# RebuttalFlow

**面向学术论文 rebuttal 的外部科研工作流编排框架。** RebuttalFlow 把审稿意见拆成可追溯的问题，将需要新证据的问题分流到协议锁定的实验，并在回复获批前核对证据究竟支持什么结论。框架通过可插拔适配器调度外部 Agent，不内嵌大模型运行时。

[English](README.md) · 简体中文 | [在线工作台](https://zhoujun-ye.github.io/RebuttalFlow/) · [快速开始](#快速开始) · [CLI 指南](docs/cli-guide.md) · [MIT 许可证](LICENSE)

[![RebuttalFlow 将已确认的问题分流至澄清、改写或实验；经校验的证据进入 Author/Critic 修订流程，发布前需单独人工批准。](docs/assets/rebuttalflow-architecture.png)](docs/assets/rebuttalflow-architecture.pdf)

[查看矢量大图（PDF）](docs/assets/rebuttalflow-architecture.pdf) · [可编辑源图（Excalidraw）](docs/assets/rebuttalflow-architecture.excalidraw)

## 工作原理

1. **审稿分流。** 每个问题都保留审稿原文和来源 ID。不同评审提出的相似问题可以聚在一起，但各自的 ID 不变。人工确认后，概念不清就引用论文章节澄清，表述问题就定位到具体修改处，缺少对照才生成实验任务。
2. **实验与证据。** 先锁定指标、随机种子和预算，再在隔离的 Git 工作树中运行代码；失败的运行也保留。跑通只说明执行成功，不代表证据可引用：漏掉种子或出现非有限指标时，校验会拦截引用。证据通过校验后，仍需人工确认它支持还是反驳论文中的具体主张。
3. **回复与审批。** Author 根据问题与证据 ID 起草回复，Critic 检查是否漏答、结论是否超出证据范围。审校通过后进入确定性检查和本地预览，**不等于获准发布**。正式提交还需要有效的提交渠道，以及绑定本次内容哈希的一次性人工审批。

外部 Agent 只接收限定范围的上下文并返回结构化提案，只有 Python Controller 能写入工作流状态。中断后可从只追加的事件日志重建快照；实验协议、运行清单、草稿和审批记录都保存在可直接检查的 `.rebuttal/` 工作区。详见[系统架构](docs/development/architecture.md)与[状态模型](docs/development/data-models-and-state.md)。

## 快速开始

在 macOS 或 Linux 上准备好 **Python 3.11+** 和 **Git**，在仓库根目录安装：

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

然后运行离线演练。演练使用脚本模拟 Agent，不需要 API Key、GPU、TeX 或 OpenReview 账号，也不会发帖。

```sh
DEMO="$(mktemp -d)"
python examples/rebuttal_demo/run.py --output "$DEMO"
diff -u "$DEMO/deliverables/R1-v1.md" "$DEMO/deliverables/R1-final.md"
```

**对比初稿和定稿时，可以重点看一处：** 初稿只写了方法占优的条件，但模拟实验在对照条件下得到相反的排序。Critic 要求补上对照；定稿报告两种条件，并把结论限定在证据支持的范围内。不运行演练，也可以直接阅读[审校记录](examples/rebuttal_demo/reference/critiques.json)和[最终回复](examples/rebuttal_demo/reference/R1-final.md)。

[完整演练](examples/rebuttal_demo/README.md)包含 23 个虚构审稿问题、10 个锁定协议和 3 份 dry-run 载荷。输出目录中的 `deliverables/verification.json` 记录了问题、任务、运行和证据的对应关系。这些模拟观测用于验证流程，不是论文实验结果。

## 其他使用方式

| 目标 | 入口 |
| --- | --- |
| 不安装，先体验流程 | 打开[在线工作台](https://zhoujun-ye.github.io/RebuttalFlow/)，逐步查看分流、退修和审批。 |
| 用已有结果审计草稿 | 使用 [`rebuttal draft evidence-audit`](docs/cli-guide.md#audit-a-draft-against-existing-results)。[公开案例](examples/public_evidence_audit/README.md)展示了如何在不调用模型的情况下找出证据支持的主张、反例和缺口。 |
| 接入外部 Agent 演练 | 按[外部 Agent 演练指南](docs/cli-guide.md#run-an-external-agent-rehearsal)选择已支持的 CLI 适配器，流程止于 dry-run。 |
| 处理自己的 OpenReview 论文 | 按[作者工作流指南](docs/cli-guide.md#respond-to-an-author-visible-openreview-forum)操作，先核对评审摘录并确认允许分享，再派发给 Agent。该流程只提出实验方案，不执行实验，终点是本地提交预检。 |
| 在本机启动工作台 | 参见[本地桥接服务指南](website/bridge/README.md)。服务仅监听本机回环地址，不提供正式发布接口。 |

## 演进路线图

已实现的阶段涵盖审稿与回复、外部 Agent 与实验执行、证据校验与可恢复编排，以及审批和发布控制。离线验收使用公开案例和模拟传输，dry-run 不代表已向 OpenReview 成功发帖。MCP 尚未实现。各阶段的范围见[实施路线图](docs/development/implementation-roadmap.md)。

## 开发与引用

开发前请阅读[开发指南](docs/README.md)和[项目约束](AGENTS.md)。[工程验证指南](docs/development/verification-and-testing.md)说明了写入中断、协议变更、证据缺失和提交回执不确定等故障场景。工作台的构建与部署见[网站开发指南](website/README.md)。

### 引用（BibTeX）

```bibtex
@software{rebuttalflow2026,
  title  = {RebuttalFlow: An External Research Workflow Orchestration Framework},
  author = {Zhoujun Ye},
  year   = {2026},
  url    = {https://github.com/Zhoujun-Ye/RebuttalFlow}
}
```
