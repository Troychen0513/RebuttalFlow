# 收到审稿意见后，从分诊到提交

这份指南用 RebuttalFlow 的现有入口组织一次作者回复。动笔前先打开当届会议或期刊的说明和实际提交表单，记下截止时间及其时区、每个回复框的长度、可见对象，以及是否接受链接、附件和新结果。ARR 当前对公共回复和逐评审回复分别规定 5,000 字符，要求文本回复并禁止外链。CVPR 2027 的 rebuttal 使用官方模板提交一页 PDF，NeurIPS 2026 主会场在 OpenReview 上按评审分别回复。把对应的字符预算填入本地配置，并按实际表单核对终稿。 [ARR 作者指南](https://aclrollingreview.org/authors#author-response) · [CVPR 2027 作者指南](https://cvpr.thecvf.com/Conferences/2027/AuthorGuidelines) · [NeurIPS 2026 主会场手册](https://neurips.cc/Conferences/2026/MainTrackHandbook)

## 先读，再决定哪些问题要答

初读遇到严厉的评语，可以先记下自己最在意的地方。时间允许时隔一段时间再读，和一位合作者一起复述对方真正想确认的事。Merrie Ringel Morris 的 CHI rebuttal 经验和 Dementia Researcher 的同伴建议都提到，冷静后更容易识别能改进论文的意见。 [Merrie 的 rebuttal 写作建议](https://cs.stanford.edu/~merrie/merrie_rebuttal_tips.pdf) · [Dementia Researcher 的同行建议](https://www.dementiaresearcher.nihr.ac.uk/how-to-respond-to-reviewers/)

在本地保留评审原文，用 `upsert_issues` 逐条登记原句、意图和一个可以复核的处置。先找到会影响主要结论的意见，再用 `rebuttal map` 找多个评审共用的分析。让团队在起草前确认每条问题如何处理。Paper2Rebuttal 先生成可审查的回复计划，ARIS 逐项核对覆盖，awesome-rebuttal 则按必要性和可行性安排补实验。这三种做法可以用现有的 Issue、`overlap_group` 和 `stance_note` 表达。 [Paper2Rebuttal](https://github.com/AutoLab-SAI-SJTU/Paper2Rebuttal/blob/f521c7f4383643ca237b3041d6b42a72e947322a/README.md) · [ARIS rebuttal skill](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/0c9813cb6ee892a946e00446a95eb37c487d48dd/skills/skills-codex/rebuttal/SKILL.md) · [awesome-rebuttal](https://github.com/xiongqi123123/awesome-rebuttal/blob/3434455fb2460b85793b4e3082bd28bf86ff7323/README.md)

| 合成审稿意见 | 用现有字段做什么 |
| --- | --- |
| R1 问长上下文结果是否来自更高的 token 预算 | 设为 `pdf_refute`，在 `pdf_anchor` 写明冻结稿里的节、表及具体比较条件。请合作者照着锚点核对一遍。 |
| R3 问有没有用同样预算比较基线 | 若确实与 R1 需要同一个对照，使用同一个 `overlap_group`。拿到结果后绑定到两条问题和对应草稿。 |
| R3 希望在另一种任务上重复报告 | 在 `stance_note` 写明缺失条件以及作者要如何限制外推。团队决定留到以后时可标为 `deferred`，方便后续找回。 |

## 写成评审和领域主席读得懂的回复

先写答案，再给能独立查到的证据和适用范围。可以先告诉读者“两个设置使用同一测试集和 token 预算”，再指向提交稿的表格或在本轮允许引用的实际结果。对局限写清目前的覆盖范围。在团队同意承诺前，把拟做和已经做的事分开记录。 [Nature Geoscience 编辑部](https://www.nature.com/articles/s41561-019-0386-7) · [ARIS 事实与承诺检查](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/0c9813cb6ee892a946e00446a95eb37c487d48dd/skills/rebuttal/SKILL.md)

合作者可以用 `rebuttal share` 逐段留言。请一位没有写这段话的人检查对方的问题是否得到回答、比较条件能否复核，以及承诺是否准确。压字时可在 `save_draft` 中锁定数字、表格占位符和结论适用条件。最后用 `check` 查看长度和遗漏，再由作者核对回复对象、匿名要求和实际提交预览。 [CLI 与 MCP 指南](cli-guide.md)

需要提交一页 PDF 时，可用 `rebuttal export --format one-page-tex` 取出本地 TeX。将正文和表格移入当届官方模板，编译后检查页数、匿名要求和实际表格。 [本地导出选项](cli-guide.md) · [CVPR 官方 TeX 模板](https://github.com/cvpr-org/author-kit/blob/main/rebuttal.tex)

## 回复后还有疑问时

更新团队记录前，先确认当前评审意见是否有新内容，并查会议允许的下一步。ARR 说明了评审未回应时可使用的正式反馈渠道，并劝作者减少重复提醒。ICLR 作者的公开讨论里也能看到等待期间的不确定性。ACL 2018 的实证分析观察到作者回复对最终评分的影响有限，且结果随初始分数等因素而异。团队可以用“主要问题答了几条、每条证据能否定位、还剩哪些局限”来复盘自己的工作。 [ARR 作者指南](https://aclrollingreview.org/authors#author-response) · [ICLR 作者讨论](https://www.reddit.com/r/MachineLearning/comments/1p5726u/d_iclr_discussion_review_rebuttal/) · [ACL 2018 数据分析](https://aclanthology.org/N19-1129/)

## 用离线示例走一次交接

在项目根目录安装 CLI 后运行。示例创建两位虚构评审、同一份实验表、两封回复和一封公共回复。

```sh
work=$(mktemp -d)
python examples/lightweight_workspace_demo/run.py --output "$work"
rebuttal --project-dir "$work" brief --reviewer R1
rebuttal --project-dir "$work" map
rebuttal --project-dir "$work" check --json
rebuttal --project-dir "$work" share --out review-pack.html
rebuttal --project-dir "$work" export --out replies
```

打开示例目录里的 `review-pack.html`，给 R1 的一句话留批注并下载 JSON。用 `rebuttal --project-dir "$work" feedback import /path/to/comments.json` 回收批注，再用 `feedback list` 看待处理内容。最后对照 `replies/R1.md` 和 `replies/R3.md` 中的数值、适用条件和相同的表格。 [示例源码与数据](../examples/lightweight_workspace_demo/README.md)
