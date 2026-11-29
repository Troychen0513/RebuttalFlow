import { useText } from "../data/i18n";
import { SectionHead } from "./Controls";

export function Roadmap() {
  const t = useText();
  const stages = [
    [
      "A",
      "0–4",
      t("Rebuttal workflow", "论文回复工作流"),
      t("Implemented & Verified", "已实现并验证"),
    ],
    [
      "B",
      "5",
      t("Proactive claim-driven research diagnosis", "主动式主张驱动科研诊断"),
      t("Next", "下一阶段"),
    ],
    ["C", "6", t("General research harness", "通用科研编排框架"), t("Planned", "规划中")],
  ];
  return (
    <section className="band tinted" id="roadmap">
      <div className="wrap">
        <SectionHead title={t("Roadmap", "路线图")} />
        <ol className="roadmap">
          {stages.map(([stage, phase, name, status], n) => (
            <li key={stage}>
              <span className="stage-id">{stage}</span>
              <div>
                <small>
                  {t("Phase", "阶段")} {phase}
                </small>
                <h3>{name}</h3>
              </div>
              <span className={"badge " + ["good", "blue", "neutral"][n]}>{status}</span>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
