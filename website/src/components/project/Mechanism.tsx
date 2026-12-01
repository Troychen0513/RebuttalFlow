import { Archive, Check, CornerUpLeft, GitBranch, Pause } from "lucide-react";
import { useText } from "../../data/i18n";
import { FigureIcon, type SymbolName } from "../FigureIcon";

function StageTitle({ n, icon, title }: { n: number; icon: SymbolName; title: string }) {
  const t = useText();
  return (
    <div className="stage-title">
      <FigureIcon name={icon} />
      <small>
        {t("Stage", "阶段")} 0{n}
      </small>
      <h3>{title}</h3>
    </div>
  );
}

export function Mechanism() {
  const t = useText();
  const branches = [
    ["clarify", t("Unclear term", "术语不清"), t("Clarify · cite a section", "澄清 · 引用章节")],
    ["edit", t("Gap in the text", "论述缺口"), t("Revise · mark the edit", "修稿 · 标出位置")],
    ["test", t("Missing control", "缺少对照"), t("Plan a test · task spec", "实验 · 拟定协议")],
  ] as const;
  const judgments = [
    [
      t("Execution validity", "执行是否有效"),
      t("Exit code 0; logs archived.", "退出码为 0，日志已归档。"),
    ],
    [
      t("Evidence validity", "证据是否有效"),
      t("Protocol matches, seeds covered, metrics finite.", "协议匹配、种子齐全、指标为有限值。"),
    ],
    [
      t("Claim support", "主张是否成立"),
      t(
        "Record support and counterevidence. A human sets the scope.",
        "记录支持与反例，由人确认主张范围。",
      ),
    ],
  ];
  return (
    <section id="mechanism">
      <h2>{t("Inside the mechanism", "工作机制")}</h2>
      <div className="stages">
        <article className="zone sky">
          <StageTitle n={1} icon="triage" title={t("Review & triage", "审稿与分流")} />
          <div className="stage-intake">
            <FigureIcon name="review" />
            <span>
              {t("Cluster quotes; keep each issue ID.", "按原话聚类，保留每个问题的 ID。")}
            </span>
          </div>
          <span className="status-chip hold">
            <Pause />
            {t("Human confirms triage", "人工确认分流")}
          </span>
          <ul className="routes">
            {branches.map(([icon, trigger, action]) => (
              <li key={icon}>
                <FigureIcon name={icon} />
                <div>
                  <small>{trigger}</small>
                  <b>{action}</b>
                </div>
              </li>
            ))}
          </ul>
        </article>
        <article className="zone mint">
          <StageTitle
            n={2}
            icon="protocol"
            title={t("Protocol, evidence & claim", "协议、证据与主张")}
          />
          <div className="lock-note">
            <b>{t("Protocol lock", "锁定协议")}</b>
            <code>protocol_hash · seeds · metrics · budget</code>
          </div>
          <div className="run-note">
            <GitBranch />
            {t("Worktree · path, time & GPU guards", "独立工作树 · 路径、时间与 GPU 守卫")}
          </div>
          <ol className="judgments">
            {judgments.map(([title, desc], i) => (
              <li key={i}>
                <b>{title}</b>
                <span>{desc}</span>
              </li>
            ))}
          </ol>
          <div className="run-note">
            <Archive />
            {t("Keep failed runs alongside successes.", "失败与成功的运行一并归档。")}
          </div>
        </article>
        <article className="zone peach">
          <StageTitle n={3} icon="critic" title={t("Draft, audit & release", "撰写、审计与发布")} />
          <div className="review-loop">
            <b>{t("Author ↔ Critic", "作者 ↔ 审校者")}</b>
            <small>
              <CornerUpLeft />
              {t("Revise for missing evidence", "遗漏证据，返回退修")}
            </small>
          </div>
          <div className="linter-note">
            <b>{t("7 deterministic checks", "7 项确定性检查")}</b>
            <small>{t("Including build checks when required", "构建相关规则按需启用")}</small>
            <code>
              char_limit · coverage · evidence_ref · latex_ref · latex_build · anonymity ·
              version_sync
            </code>
          </div>
          <div className="publisher-fence">
            <FigureIcon name="publisher" />
            <div>
              <b>{t("Isolated Publisher", "隔离发布器")}</b>
              <small>{t("One-use SHA-256 approval", "一次性 SHA-256 审批")}</small>
            </div>
          </div>
          <small>
            {t("A dry-run payload is not a live receipt.", "预演载荷不是真实提交回执。")}
          </small>
        </article>
      </div>
    </section>
  );
}

export function Contrast() {
  const t = useText();
  const rows = [
    [
      t("Review", "审稿"),
      t("A summary drops a subquestion", "自由摘要遗漏子问题"),
      t("Quotes + issue IDs + confirmed routes", "原话、问题 ID 与人工分流"),
    ],
    [
      t("Experiment", "实验"),
      t("A successful run becomes a claim", "跑通就写成结论"),
      t("Locked protocol; failed runs stay on record", "先锁协议；失败运行也留档"),
    ],
    [
      t("Reply", "回复"),
      t("One draft, unchecked scope", "一次起草，范围未经核查"),
      t("Author–Critic revision + deterministic checks", "作者与审校者往返退修，再做确定性检查"),
    ],
    [
      t("Release", "发布"),
      t("Chat history and shared credentials", "状态散落对话，凭证混用"),
      t("Replayable ledger + approval bound to the text", "可重建的账本，审批绑定正文"),
    ],
  ];
  return (
    <section>
      <h2>{t("Why a harness?", "为什么需要外部编排？")}</h2>
      <table className="contrast">
        <thead>
          <tr>
            <td />
            <th scope="col">
              <FigureIcon name="agent" />
              {t("Ad-hoc coding agent", "临时调用 Agent")}
            </th>
            <th scope="col">
              <FigureIcon name="controller" />
              RebuttalFlow Harness
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, before, after]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td>{before}</td>
              <td>
                <Check size={14} />
                {after}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
