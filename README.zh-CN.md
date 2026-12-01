<h1 align="center"><img src="docs/assets/readme-cover.svg" width="100%" alt="RebuttalFlow"></h1>

<p align="center"><strong>回复里的每个结论，都能找到来处。</strong><br>
把审稿意见拆成问题，为回复附上证据，最后由作者决定提交哪一版。</p>

<p align="center">
  <a href="https://zhoujun-ye.github.io/RebuttalFlow/#studio"><strong>免安装体验</strong></a> ·
  <a href="https://zhoujun-ye.github.io/RebuttalFlow/">项目主页</a> ·
  <a href="#快速开始">离线演练</a> ·
  <a href="docs/cli-guide.md">CLI 指南</a> ·
  <a href="README.md" lang="en">English</a>
</p>

## 工作原理：一条意见如何变成回复

写 rebuttal（给审稿人的正式回复）时，你可以从评审的一句原话出发，找到对应的实验、表格和改过的草稿。合作者问「这句话凭什么这样写」，你能把依据拿出来；至于证据够不够、最终交哪一版，仍由作者决定。

[![完整工作流：已确认的问题分流到澄清、修稿或实验；核验后的证据进入撰写与审校，最后由人工审批。](docs/assets/rebuttalflow-architecture.png)](docs/assets/rebuttalflow-architecture.png)

| 阶段 | 作者要判断什么 | 工具留下什么 |
| --- | --- | --- |
| **读准问题** | 引用论文就能澄清，还是需要改文字、补实验？ | 每条问题（issue）都有原话和编号。几位评审问了相似的问题，可以一起处理，但不会丢失出处。 |
| **核对证据** | 运行前先定好比较对象、指标和随机种子。结果在哪些条件下成立？ | 锁定的实验方案（protocol）、每次运行记录（包括失败的），以及与主张对应的证据。 |
| **审定回复** | 起草者（Author）写回复，审校者（Critic）查漏答和夸大，作者最后核对正文及发送对象。 | 初稿、退修理由、定稿和检查报告。审批只对核对过的那一版有效。 |

**跑通、证据有效、主张成立，是三件不同的事。** 程序正常退出，只说明它跑完了。按约定收齐对照和种子，才有可核对的证据。就算证据完全有效，也可能恰好反驳你想写进回复的那句话。

### 研究贡献

RebuttalFlow 把 rebuttal 看成一个**受约束的证据生产过程**，而不仅是生成回复。基本单位是一条审稿问题：从评审原话出发，追溯到新实验或已有证据、被支持或被反驳的主张，以及作者最终核准的确切回复。

1. **把补证据的要求变成受控实验。** 先区分澄清、修稿和实证问题；实证任务先锁定实验协议，再检查独立 Git Worktree 中的代码变更，每次运行单独归档，失败也保留。外部 Coding Agent 可以提出方案或实现代码，但工作流状态由 Python Controller 管理。[实验协议与执行](docs/development/experiments-and-evidence.md)
2. **把跑通、证据有效和主张成立拆开。** 跑完不等于数据合格，合格的数据也可能反驳主张。系统分别记录证据及其与主张的关系，并检查引用的证据是否仍然有效。已有结果也可走独立审计：对照导入的表格逐项判断**支持、反驳或证据不足**，不必重跑实验。这条路径需要结构化输入，不会自动核验任意自然语言。[证据校验](src/rebuttalflow/controller/evidence_ctrl.py) · [公开表格审计](examples/public_evidence_audit/)
3. **让人工审批绑定到真正发送的内容。** Controller 核对当前审校上下文，将审批绑定到确切回复和提交目标，涉及编译稿时还会绑定 PDF。改动正文后，旧审批失效；提交由独立 Publisher 执行。这保护的是「审过的版本就是要发送的版本」，不等于科学结论一定正确。[审批与发布设计](docs/development/security-and-interfaces.md)

**与相关工作的区别。** [RebuttalAgent](https://arxiv.org/abs/2601.15715) 则侧重理解评审立场和制定说服策略。 [DRPG](https://aclanthology.org/2026.findings-acl.2051/) 已经做审稿问题拆解、稿件证据检索和回复规划；[Paper2Rebuttal](https://aclanthology.org/2026.acl-long.2140/) 也提供可检查的证据规划与人工检查点，因此「规划透明」或「有人把关」本身并不是创新。[The Agentic Scientist](https://pub.sakana.ai/agentic-scientist/) 同样编排外部 Coding Agent 开展有证据支撑的实验。RebuttalFlow 的区别在于把这些机制串成一条面向 rebuttal 的链：**审稿问题 → 锁定实验或导入结果 → 主张核验 → 作者核准的确切回复**。这是系统设计与评价目标的区别，不是已经测出的性能排名。

## 看一次真实模型演练：从审稿意见到回复

当评审要求补一组对照，回复会怎么变？在这次独立的 **GPT-6.1-Sol** 演练中，规划器将 23 条虚构问题分流，锁定了三个实验协议。针对「顺序无关时，分桶还会更好吗」，生成的 CPU 实验发现：在无序样本上改变噪声水平，两种表示的排名就会反转。作者初稿把这个反例写进了回复，而不是宣称分桶总是更好。

[![一个案例从头读到尾：审稿原话、锁定的实验、四组结果，以及对 R1-Q01 的完整回复（中文翻译）。模拟数据，非论文结果。](docs/assets/showcase-zh.png)](docs/assets/showcase-zh.png)

可以对照阅读 [R1 四个问题的整封英文原稿](website/src/data/showcase-r1.txt) 和 [Q01 的锁定协议及跨种子结果](website/src/data/research-showcase.json)。信中分别回答：反例如何限制结论（Q01）、对象属性与空间关系有何不同（Q02）、观测受噪声干扰与训练标签出错有何区别（Q03），以及实测结果为什么不能当作定理（Q04）。三个 CPU 实验均已完成。下一封 R2 草稿超出 9,500 字符上限，流程停止；两封信都未经 Critic 审校，也没有发布。

## 第一次来，从哪里开始？

假设审稿人问：「如果顺序不重要，你的方法还会更好吗？」初稿列出了**有序**条件下的好成绩。数字没写错，但答非所问。在这个[离线演练](examples/rebuttal_demo/reference/R1-final.md)里，审校者要求补上**无序**对照：两种方法的排名恰好反转。定稿保留两组结果，明确告诉评审：有序条件下的优势没有延续。这里用的是模拟数据，不是论文成绩。

| 你现在想做什么？ | 从这里开始 | 最后能得到什么？ |
| --- | --- | --- |
| 先看看它是怎么工作的 | [打开在线工作台](https://zhoujun-ye.github.io/RebuttalFlow/#studio) | 在浏览器里走一遍流程，亲手做两次确认。不用安装，不用账号。 |
| 在电脑上拿到一份完整的回复 | [本地快速开始](#快速开始) | 三封定稿、修改前的版本、证据和提交预览。不调用大模型。 |
| 已经有实验表格，想核对草稿 | [看公开案例](https://zhoujun-ye.github.io/RebuttalFlow/#evidence-audit) · [换成自己的表格](#核对草稿) | 逐句核验指定的比较，不需要重跑实验。 |
| 想接入外部 Agent，或处理真实评审 | [从演练走向自己的论文](#自己的论文) | 了解虚构评审演练与私有评审工作流各自的准备条件、费用和边界。 |

### 第一遍：什么都不装，在浏览器里试一次

1. 打开[在线工作台](https://zhoujun-ye.github.io/RebuttalFlow/#studio)，右上角切换到 **中文**。保持 **沙盒演练**，点 **载入示例**，再点 **运行工作流**。这一步用示例即可，不要填自己的论文链接或密码。
2. 第一次暂停时，在检查面板逐条看三条评审原话，勾选后点 **确认并继续**。这里确认的是「系统理解的问题，真的是评审问的吗」，不是批准实验结论。
3. 点画布中的证据节点看对照结果，再点撰写节点，看初稿漏了什么、定稿补了什么。画布下方的事件日志记录了这一路发生的变化。
4. 第二次暂停时点 **签发审批并预演**。你会看到准备提交的内容，但**没有发帖**。这就是 *dry-run*（预演）。想试试审批为什么要绑定原文？重置后再走一次，在第二道门改一个字符，看看旧审批还能不能用。

<a name="快速开始"></a>

## 本地快速开始：生成第一封回复

**准备条件：** macOS 或 Linux、Git、**Python 3.11 或更高版本**。打开一个终端，下面几步在同一窗口完成。下载代码和安装依赖需要联网，装好后演练可以离线运行。**不需要 API Key、GPU、LaTeX 或 OpenReview 账号。** 不想配置环境，或者正在用 Windows，可以先用上面的在线工作台。

**第一步：下载项目。** 如果已经下载过，直接进入含有 `pyproject.toml` 的 RebuttalFlow 文件夹，不必重复克隆。

```sh
git clone https://github.com/Zhoujun-Ye/RebuttalFlow.git
cd RebuttalFlow
python3 --version
```

**第二步：给项目建一个独立的 Python 环境。** 这样安装依赖不会改动系统 Python。如果上一步显示 3.9 或 3.10，请先准备 3.11+ 的解释器；例如已装好 `python3.12`，就用它代替下面第一行里的 `python3`。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
rebuttal --help
```

看到 `rebuttal` 的命令列表，说明安装成功。第一次演练不用配置 Agent，也不用先运行 `rebuttal init`。

**第三步：运行虚构评审演练。** 第一行创建一个新的空目录，用变量 `DEMO` 记住位置。第二行会把这次的全部结果放进去。

```sh
DEMO="$(mktemp -d)"
python examples/rebuttal_demo/run.py --output "$DEMO"
```

看到 **`Verified; no submission.`** 和结果路径，就说明跑完了，并未提交。演练包含三位虚构评审的 23 个问题和 10 个小型 CPU 实验。程序确实在本机执行；数据、起草、审校和审批都是为演练设计的，不能当作真实论文证据。

**第四步：先读回复，不必先翻日志。** 第一行列出交付文件，第二行直接在终端显示第一位评审的定稿：

```sh
ls "$DEMO/deliverables"
cat "$DEMO/deliverables/R1-final.md"
```

| 打开哪个文件（都在 `$DEMO/deliverables/` 下） | 带着什么问题读？ |
| --- | --- |
| `R1-v1.md` → `critiques.json` → `R1-final.md` | 在初稿和定稿中找到 **R1-Q01**。初稿少了哪一组对照？中间的审校记录告诉你为什么要改。 |
| `verification.json` | 某条问题对应哪次运行、哪份证据？这里的 `published: 0` 表示没有发布，正是预期结果。 |
| `preview.json` 和 `R1-dry-run.json` | 准备提交的正文和你核对的定稿是否一致？这两个文件是本地预览，不是真实提交回执。 |

想往下追一层，原始运行记录在 `$DEMO/.rebuttal/runs/`。`.rebuttal/` 是隐藏的工作记录目录；日常阅读先看 `deliverables/` 就好。临时目录不适合长期保存；要保留一轮结果，把 `--output` 指向自己选的**新目录**。[完整演练说明](examples/rebuttal_demo/README.md) · [不安装，直接读定稿](examples/rebuttal_demo/reference/R1-final.md)

<a name="核对草稿"></a>

## 已经有实验结果？可以只做证据核验

不必把自己的论文接入整套工作流。装好项目后，在仓库根目录先用 [Noise2Same 案例文件](examples/public_evidence_audit/README.md)试一次。输入是公开评审、已发表的表格和一份为核验编写的示意草稿，**不是论文作者当年的回复**。

```sh
CASE=examples/public_evidence_audit
rebuttal draft evidence-audit --reviews "$CASE/reviews.yaml" \
  --results "$CASE/results.yaml" --draft "$CASE/draft.yaml"
```

终端会打印逐条核验报告。**这个样例返回退出码 4 是预期行为**：有内容需要复核，不是安装坏了。要换成自己的材料，先把这三个文件复制到 Git 仓库之外的私有目录：

```sh
CASE="$(mktemp -d)"
cp examples/public_evidence_audit/*.yaml "$CASE/"
printf '在编辑器中打开此目录：%s\n' "$CASE"
```

- **`reviews.yaml`：** 给每个问题一个编号，保留评审原话。
- **`results.yaml`：** 填写数据出处、指标、单位，以及可直接比较的条件。没有测的不要填成零。
- **`draft.yaml`：** 摘录需要核验的原句，写出关联的问题编号及具体比较。编辑好副本后，在同一终端重新运行上面的 `rebuttal draft evidence-audit` 命令，不要把 `CASE` 改回示例目录。

工具只检查**你明确标注的比较**，不会自动找出所有漏标的结论，也不能代替人判断基线是否公平。[查看输入格式和退出码](docs/cli-guide.md#audit-a-draft-against-existing-results)

<a name="自己的论文"></a>

## 从演练走向自己的论文

- **想试真实 Agent，但先不用私有评审：** 按[外部 Agent 演练指南](docs/cli-guide.md#run-an-external-agent-rehearsal)，在 macOS 接入已配置的 Codex 或 Claude Code CLI。它仍使用虚构问题，但与上面的脚本演练不同，会消耗订阅额度或 API 费用，结果也可能不同。
- **要处理自己在 OpenReview 上可见的评审：** 从个人 macOS 终端进入[作者工作流](docs/cli-guide.md#respond-to-an-author-visible-openreview-forum)，或使用[本机工作台](website/bridge/README.md)。工作区放在 Git 仓库外；只有在会议规则允许、且亲自核对即将发送的摘录后，才授权外部 Agent 处理。此路径**只提议实验，不执行实验、不改论文**，终点是本地提交预检。没有正式 rebuttal 邀请，不改走 Public Comment。
- **想理解或扩展框架：** 外部 Agent 提方案，只有 Python 控制器能写入核心状态。协议、运行和草稿保存在文件里；状态可从只追加的 `.rebuttal/state/events.jsonl` 重建。[系统架构](docs/development/architecture.md) · [数据模型](docs/development/data-models-and-state.md)

**只看真实评审工作流的计划，不登录也不发送数据：** 安装完成后可以原样运行下面的占位示例。注意这里的 `--dry-run` 在 `review` **之前**，意思是只打印计划，不创建工作区、不调用模型。看到 `"network_accessed": false` 和 `"experiments": "design only"` 就是预期结果。准备处理真实材料时再按作者指南配置账号、确认共享范围。

```sh
rebuttal --dry-run --project-dir "$HOME/rebuttal-private/my-paper" review codex \
  'https://openreview.net/forum?id=YOUR_FORUM_ID' --actor human:YOUR_NAME
```

### 第一次使用时的常见问题

| 遇到什么 | 怎么处理 |
| --- | --- |
| 新开终端后提示 `rebuttal: command not found` | 回到项目文件夹，执行 `. .venv/bin/activate`，再试 `rebuttal --help`。原环境还在就不用重装。 |
| 提示找不到 `examples/rebuttal_demo/run.py` | 在下载的 **RebuttalFlow** 文件夹运行脚本，不是在保存结果的目录运行。 |
| 提示拒绝覆盖目录 | 这是为了保留旧结果。重新执行 `DEMO="$(mktemp -d)"`，用新目录再跑，不要删旧目录。 |
| 浏览器停在那里，没继续跑 | 查看检查面板的待确认审批。第一道门需要勾选三条原话，**确认并继续**才会启用。 |

<a name="演进路线图"></a>

## 📍 项目进展

**已实现：** 审稿分流、实验执行、证据检查、可恢复工作流、审批与发布控制。**规划中：** MCP 适配器。离线验收使用测试样例和模拟传输，dry-run 不是 OpenReview 的真实提交回执。[实施路线图 →](docs/development/implementation-roadmap.md)

**还需要回答的三个问题：**

- **框架能否让回复更可靠？** 在公开或经授权的评审上，用相同模型和预算，对比直接提示、基于证据的回复规划工作流，以及不加约束的 Coding Agent。由人工盲评主张是否有证据、审稿问题是否答全，同时报告未解决问题、完成率、作者投入和计算成本。把「已有证据」和「必须补实验」两类任务分开统计。
- **哪些约束真正起作用？** 分别去掉协议锁和主张核验做消融，并加入缺失条件、运行失败、相反结果和过期产物。既统计漏拦，也统计有效主张被误拦的情况。审批完整性则用独立的确定性故障测试检验。
- **脱离演练还能否走通？** 选一个真实论文实验，固定环境，用独立评估程序检查代码是否真的实现了锁定的对照；只校验协议哈希不能回答这个问题。再演练完整的作者审批与提交预演。当前 GPT-6.1-Sol 展示停在草稿超长处；后续应验证能否在明确预算内压缩、保留证据与问题覆盖，并记录改动。公开表格案例只验证已标注的主张，不等于核验自由文本或完成整篇论文复现。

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
