# 只写回复的 rebuttal 演练

从三位虚构评审的评论开始，在本地运行配对实验，写逐条回复，经过 Critic 退修、Author 修改和再次审校，最后预览三份提交载荷。**不读取真实论文或私有评审，不修改 LaTeX，不发布。** 想先看成品，可以直接读 [R1 最终回复](reference/R1-final.md)、[R2 最终回复](reference/R2-final.md)、[R3 最终回复](reference/R3-final.md) 和 [六份审校记录](reference/critiques.json)。

## 从零运行

需要 Python 3.11+、Git 和 POSIX shell（macOS / Linux）。在仓库根目录执行：

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
DEMO="$(mktemp -d)"
python examples/rebuttal_demo/run.py --output "$DEMO"
```

已有环境可直接执行最后两行。安装依赖以后，演练完全离线；不用配置 API key、OpenReview 账号、LLM、GPU 或 TeX。脚本会打印实际工作目录。想长期保留结果，可把 `--output` 指向一个新的本地目录；不会覆盖非空目录。每次重跑用新目录，失败的运行会留在原地供检查。

## 看一个问题走完全程

以 **R1-Q01** 为例：评审问「如果物体顺序无关，离散偏置仍然比连续偏置好吗？」

1. [模拟评论](reviews.yaml)里的这条问题走实验路线。[实验设计](designs.yaml)中 `relation` 的假设是：分桶可能帮助区分顺序，但不一定有普遍优势。对照无偏置、连续和分桶三种方法，分别在有序、无序两组里运行；每个种子在所有条件复用同一批 256 个抽样。先锁定协议，再由工作树中的 CPU 子进程写出观测，不是把预填的表当作运行结果。
2. Author 第一版只引用有序条件。Critic 要求补全无序对照。第二版引用同一份已校验 Evidence 中两种方法的无序结果，承认排序反转，而不是把第一版的结论写得更强。可以对比 `deliverables/R1-v1.md` 和 `deliverables/R1-final.md`。
3. Critic 接受不等于批准发布。确定性审计通过后，演练用身份 `human:demo-fixture` 为每份最终文本单独出具模拟审批。脚本调用安装好的 `rebuttal submit --approval … --dry-run`，核对论坛、回复目标、UTF-8 正文及其 SHA-256，并检查事件日志未变、票据未使用。没有 PDF，因此 `pdf_hash` 是 `null`。

全例共 23 条问题：11 条实验、7 条澄清、5 条写作建议。两条迁移问题共享同一协议，因此一共运行 10 个实验，三个种子产生 183 行观测。写作建议仅用「我们会如何表述」，不暗示已改正文。[模拟器](experiment.py)中的概率和成本公式人为设定；它们能检验流程，不能证明真实模型的性能或硬件开销。

## 在工作目录里看什么

| 路径（相对 `$DEMO`） | 内容 |
| --- | --- |
| `forum.json` | 真正导入 harness 的本地论坛，只有虚构评论，不含回复答案 |
| `fixture/`、`experiment-code/` | 本次使用的模拟评论、实验设计、角色脚本，以及锁定模拟器和抽样数据的独立 Git 仓库 |
| `.rebuttal/tasks/`、`.rebuttal/runs/` | 锁定的任务协议、独立运行、代码改动和原始指标 |
| `.rebuttal/evidence/`、`.rebuttal/dispatches/` | 验证后的证据和每次外部角色交接的上下文、提案 |
| `deliverables/*-v1.md`、`critiques.json`、`*-final.md` | 每位评审的初稿、两轮审校、定稿（均在 `deliverables/`） |
| `deliverables/preview.json`、`deliverables/*-dry-run.json` | 审校后的完整预览及三份实际 CLI 生成的 dry-run |
| `deliverables/verification.json` | Issue → Task → Run → Evidence 对应关系、指标哈希及审批/发布计数 |

```sh
rebuttal --project-dir "$DEMO" --json status
rebuttal --project-dir "$DEMO" --json preview
diff -u examples/rebuttal_demo/reference/R1-final.md "$DEMO/deliverables/R1-final.md"
```

[角色脚本](roles.py)是可重复的外部进程，不是每次请真人或在线模型来评审。Critic 用固定规则核对段落、证据引用和指定的缺失对照，不是开放式学术审稿器。审批只代表这个虚构项目的测试；脚本没有 live 模式。各次运行的回复、指标和审校结论可比较，但运行 ID、时间和审批票据是新生成的。`reference/` 从一次成功运行中导出，只用于阅读和回归对照，不作为输入。

安装开发依赖 `python -m pip install -e '.[dev]'` 后，可运行 `pytest -q tests/integration/test_rebuttal_demo.py`。这个测试会从空目录重跑、逐字对照三封定稿，还会对调第二版回复中的一组数字，验证 Critic 确实退修而不是按版本号放行。
