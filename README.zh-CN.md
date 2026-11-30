# <img src="website/public/mark.svg" width="32" height="32" alt=""> RebuttalFlow

[English](README.md) · **中文**

**从审稿人的一句提问，追溯到作者回复所依据的证据。** 外部编码智能体负责设计实验、起草回复；Python 控制器负责锁定实验协议、记录每次运行，并核对待提交的文本是否就是作者批准的那一版。

**[打开交互演示 ↗](https://zhoujun-ye.github.io/RebuttalFlow/)** · [本地运行](#运行离线演练) · [CLI 使用指南](docs/cli-guide.md) · [系统架构](docs/01_architecture.md)

[![工作台暂停在「确认分流」：左侧是八个工作流节点，右侧是等待核对的审稿问题](docs/assets/workflow-studio-zh.png)](https://zhoujun-ye.github.io/RebuttalFlow/)

*工作台会在这里暂停，等你核对审稿人的问题。到最后一道审批时，试试把已批准的回复改一个字。演示无需账号，不会向 OpenReview 发帖；进入后可在右上角切换中文。*

## 初稿漏掉的那组对照

> 如果顺序并不重要，把偏移量分桶，还会比使用连续偏移量更好吗？

给审稿人 R1 的初稿只报告了有序配对的结果。审校者（Critic）要求补上无序对照，于是作者在[修订后的回复](examples/rebuttal_demo/reference/R1-final.md)中必须解释两组结果：

| 配对条件 | 分桶偏移准确率 | 连续偏移准确率 |
| --- | ---: | ---: |
| 有序 | **82.3%** | 74.9% |
| 无序 | 73.7% | **78.0%** |

排序反转了。作者需要收窄结论，说明优势只出现在有序条件下，而不是更用力地为原结论辩护。这些数字是**离线模拟观测，不是论文结果**。[查看审校记录](examples/rebuttal_demo/reference/critiques.json)。

## 运行离线演练

在 macOS 或 Linux 上安装 **Python 3.11+** 和 **Git**，然后从仓库根目录运行：

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
DEMO="$(mktemp -d)"
python examples/rebuttal_demo/run.py --output "$DEMO"
```

装好依赖后，不用联网，也不需要模型、GPU 或论文原稿。演练会处理 23 个虚构审稿问题，按预设随机种子运行 10 个 CPU 实验，为三封回复各做一次模拟提交。运行后可以逐行比较 R1 的初稿和定稿：

```sh
diff -u "$DEMO/deliverables/R1-v1.md" "$DEMO/deliverables/R1-final.md"
```

## 选择工作流

| 我想做什么 | 从哪里开始 | 运行方式与边界 |
| --- | --- | --- |
| 核对一封回复背后的证据 | [离线演练详解](examples/rebuttal_demo/README.md) | 在本地对照已锁定的协议、每次运行的观测、审校记录和最终回复。 |
| 让真实编码智能体处理虚构审稿意见 | [Codex 演练](docs/cli-guide.md#run-a-codex-rehearsal) | 需要在 macOS 上登录 Codex CLI，消耗订阅额度，最后只做模拟提交。 |
| 回复自己作为作者有权查看的评审 | [作者私有工作流](docs/cli-guide.md#respond-to-an-author-visible-openreview-forum) | 以只读方式登录 OpenReview。向 Codex 分享前，先核对选中的原文，并确认会议政策允许。 |
| 在工作台中使用私有工作区 | [本地桥接服务](website/bridge/README.md) | 服务只在自己电脑上运行，不在 GitHub Pages 上运行，也不提供正式发布接口。 |

## 框架检查什么

- **跑通不等于证据有效。** 进程正常退出，不能证明实验遵守了协议。失败的运行和不利的观测都保留在记录里。
- **证据有效不等于结论成立。** 即使测量结果已通过校验，也要明确它支持的是哪一项具体主张。审稿意见、协议、运行记录和回复都有文件可查。
- **定稿不等于获准发布。** 审校通过与人工批准是两件事。审批绑定确切的文本和目标位置；正式提交由[独立发布器](docs/cli-guide.md#review-and-approve-one-response)单独处理。

参与开发可从[设计文档索引](docs/README.md)或[网站构建与部署指南](website/README.md)开始。
