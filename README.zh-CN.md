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

## 一条反例，牵动三封回复

R1 信里的数字改了，R3 的信还留着旧值；打乱顺序后实验优势反转，正文却仍说「普遍有效」；换了几次对话，大家都以为那条大规模实验的意见已经有人回了。

继续用自己的编辑器和 Agent。RebuttalFlow 在本地 `.rebuttal/` 目录保留原话、证据、改稿与回复。已关联的结果变化时，可以查到哪些信要改；没改齐，默认不能导出。它核对记录之间的关系，不替作者判断科学真伪。

<a name="快速开始"></a>

## 五分钟上手：按需要选一档

先安装一次：需要 Git 和 Python 3.11+（macOS 或 Linux）。已有仓库可跳过克隆。安装依赖可能需要联网；下列样例装好后可离线运行，不用账号或 API Key。

```sh
git clone https://github.com/Zhoujun-Ye/RebuttalFlow.git
cd RebuttalFlow
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

### 第一档：先核对一份现有草稿

在仓库根目录运行，不建工作区。[Noise2Same 公开案例](examples/public_evidence_audit/)用已发表的结果核对一份示意草稿，不是原作者的回复。

<a name="核对草稿"></a>

```sh
CASE=examples/public_evidence_audit
rebuttal draft evidence-audit --reviews "$CASE/reviews.yaml" \
  --results "$CASE/results.yaml" --draft "$CASE/draft.yaml"
```

**预期退出码是 4**：报告会指出哪些比较不成立，并给出对应条件。换成自己的三个输入文件，即可核对你明确标注的主张。这一步不保存草稿、不提交。

### 第二档：在论文目录里接入 Agent

在含有 `reviews.md` 的私有论文目录运行。用 `# R1`、`# R2` 等标题区分评审。第一条命令只归档原话，不会把导入过的问题当成已答复。

```sh
rebuttal review import-text reviews.md
rebuttal setup codex
rebuttal setup codex --write
rebuttal next
```

按实际客户端把 `codex` 换成 `claude` 或 `cursor`。先预览再 `--write`，只改项目级配置，不覆盖已有冲突设置。重新在客户端打开该项目，请 Agent 引用原话、合并重叠关切并提出计划。人核对原话和版本后再确认。下面用的是**示意文件名和问题 ID，请替换成自己的**：

```sh
rebuttal plan confirm --all-proposed --actor human:author --reason "Checked quoted issues and scope"
rebuttal evidence import --file shuffled.csv --issue R1-Q1 --issue R3-Q1 --actor human:author
rebuttal manuscript sync M1 --base HEAD --issue R2-Q1 --summary "Defined k in Methods" --actor human:author
rebuttal audit
rebuttal export
```

导入反例时应提供明确的主张判断（[映射格式](docs/cli-guide.md#use-existing-results-and-manuscript-edits)）；不能凭一个负号决定主张被反驳。只改 R1、漏改 R3 时，审计和严格导出仍可能返回 **4**。补齐后重跑，两者通过才得到可粘贴的逐评审 Markdown。导出不是发帖。

### 第三档：检查整条证据链，或按需补实验

回到仓库根目录运行[三评审合成演练](examples/lightweight_workspace_demo/)。它实际记录 Git 改稿、导入外部反例、改动一个获批数字，并演示漏改时被拦截、改齐后导出。最后一条命令打印三视图检查台的本机地址；用 Ctrl-C 停止。

```sh
DEMO="$(mktemp -d)"
python examples/lightweight_workspace_demo/run.py --via mcp --output "$DEMO"
cat "$DEMO/rebuttal-export/R3.md"
rebuttal ui --project-dir "$DEMO" --port 0
```

在新空目录用 `--via cli` 可复现不用 MCP 的同一流程。确需新实验时再用[协议锁和 Worktree](docs/cli-guide.md#run-a-local-experiment)，用 `workflow run --response-only` 和 `workflow resume` 推进到人工决策点。检查台和 MCP 都不能签发或提交。原有的[十次 CPU 实验演练](examples/rebuttal_demo/)和[免安装在线沙盒](https://zhoujun-ye.github.io/RebuttalFlow/#studio)仍可使用。

**哪些做过实测？** 见[双路径离线记录](examples/eval_harness/offline-report.md)。[三组对照评测套件](examples/eval_harness/)记录耗时、Token、人工同步和盲评指标，尚无真实模型对照成绩。五分钟是上手目标，不是已验证的真人用时。

<a name="自己的论文"></a>

**真实私有评审：** 只有会议规则允许时才把摘录交给外部 Agent。参见[作者可见论坛指南](docs/cli-guide.md#respond-to-an-author-visible-openreview-forum)。没有正式 rebuttal 邀请，不改走 Public Comment。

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

<a name="演进路线图"></a>

## 📍 项目进展

**已本地实现：** CLI、12 个 stdio MCP 工具、可选 Thin Skill、三视图检查台、逐评审导出，以及既有的受控实验工作流。离线验收使用测试样例和模拟传输，dry-run 不是 OpenReview 的真实提交回执。[实施路线图 →](docs/development/implementation-roadmap.md)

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
