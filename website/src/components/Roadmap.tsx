import { useText } from "../data/i18n";

export function Roadmap() {
  const t = useText();
  const stages = [
    [
      "A",
      "0–4",
      t("Rebuttal workflow", "论文回复工作流"),
      t("Available", "已实现"),
      t(
        "Trace reviews through locked experiments, audited replies, and human approval.",
        "从审稿问题追踪到锁定实验、回复审计与人工审批。",
      ),
    ],
    [
      "B",
      "5",
      t("Proactive claim-driven research diagnosis", "主动式主张驱动科研诊断"),
      t("Planned", "规划中"),
      t(
        "MCP adapter and pre-submission checks for claims with weak or conflicting evidence.",
        "MCP 适配器；投稿前排查证据薄弱或矛盾的主张。",
      ),
    ],
    [
      "C",
      "6",
      t("General research harness", "通用科研编排框架"),
      t("Vision", "远景"),
      t(
        "Reuse the evidence and approval kernel for reproduction and ablation plugins.",
        "复用证据与审批内核，以插件支持论文复现和消融实验。",
      ),
    ],
  ];
  return (
    <section className="band tinted" id="roadmap">
      <div className="wrap">
        <h2 className="roadmap-title">{t("Roadmap", "路线图")}</h2>
        <ol className="roadmap">
          {stages.map(([stage, phase, name, status, summary], n) => (
            <li key={stage}>
              <span className="stage-id">{stage}</span>
              <div>
                <small>
                  {t("Phase", "阶段")} {phase}
                </small>
                <h3>{name}</h3>
                <p>{summary}</p>
              </div>
              <span className={"badge " + ["good", "blue", "neutral"][n]}>{status}</span>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
