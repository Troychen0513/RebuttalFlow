import { useText } from "../../data/i18n";
import trace from "../../data/research-showcase.json";
import recordUrl from "../../data/research-showcase.json?url";
import { FigureIcon, type SymbolName } from "../FigureIcon";
import { ShowcaseReply } from "./ShowcaseReply";
import "../../styles/showcase.css";


const questions = [
  [
    "如果顺序无关，分桶偏移仍会胜过连续偏移吗？",
    "Test both label rules at matched noise levels.",
    "匹配噪声，分别测试有序和无序标签。",
  ],
  [
    "报告的均值是按随机种子还是按样本加权？",
    "Ask for the denominator before interpreting the mean.",
    "先确认分母，再解释均值。",
  ],
  [
    "请区分离散编码的设计动机和数学保证。",
    "Describe an inductive bias, not a theorem.",
    "说明归纳偏置，不把动机写成定理。",
  ],
];

function PanelTitle({ icon, children }: { icon: SymbolName; children: string }) {
  return (
    <h3>
      <FigureIcon name={icon} />
      {children}
    </h3>
  );
}

export function ResearchShowcase() {
  const t = useText();
  const routes: Record<string, string> = {
    empirical: t("Test", "实验"),
    clarification: t("Clarify", "澄清"),
    writing: t("Revise", "修稿"),
  };
  return (
    <section id="showcase" aria-labelledby="showcase-heading">
      <div className="research-showcase">
        <div className="case-heading">
          <div>
            <small>
              {t(
                "Recorded research rehearsal · Fictional peer reviews",
                "真实模型演练记录 · 虚构评审",
              )}
            </small>
            <h2 id="showcase-heading">
              {t("Showcase: Does binning still help when order doesn't matter?", "Showcase：顺序无关时，分桶仍然有用吗？")}
            </h2>
          </div>
          <code>{trace.model}</code>
        </div>
        <div className="case-flow">
          <section className="zone sky">
            <div className="case-rail">
            <PanelTitle icon="triage">{t("01 · Triage", "01 · 问题分流")}</PanelTitle>
            <p className="case-note">
              {t(
                "23 issues: 15 empirical · 3 clarify · 5 revise",
                "23 条问题：15 条实证 · 3 条澄清 · 5 条修稿",
              )}
            </p>
            </div>
            <ol>
              {trace.issues.map((issue, i) => (
                <li className="case-paper" key={issue.id}>
                  <div className="case-label">
                    <code>{issue.id}</code>
                    <b>{routes[issue.route]}</b>
                  </div>
                  <blockquote>{t(issue.quote, questions[i][0])}</blockquote>
                  <p className="case-action">↳ {t(questions[i][1], questions[i][2])}</p>
                </li>
              ))}
            </ol>
          </section>
          <section className="zone mint">
            <div className="case-rail">
            <PanelTitle icon="protocol">{t("02 · Locked test", "02 · 锁定实验")}</PanelTitle>
            <p className="case-note">
              <code>
                {trace.issueId} → {trace.plan.key}
              </code>
            </p>
            </div>
            <div className="case-paper case-protocol">
              <div>
              <b>{t("Change the representation", "只改变表示方式")}</b>
              <p>
                {t(
                  "Same nearest-neighbor rule and tie breaker; compare raw offsets with eight equal-width bins.",
                  "使用相同的最近邻规则和平局处理，比较原始偏移与八个等宽分桶。",
                )}
              </p>
              <code className="case-param">{t("Range", "取值区间")} [−1, 1]</code>
              </div><div>
              <b>{t("Hold the observations fixed", "固定观测")}</b>
              <p>
                {t(
                  "Reuse offsets and noise draws across arms. Evaluate on 400 independent test examples per seed.",
                  "两组复用偏移和噪声抽样。每个种子在 400 个独立测试样本上评估。",
                )}
              </p>
              <code className="case-param">{t("Noise σ", "噪声 σ")} = 0.05 / 0.20</code>
              </div><div>
              <b>{t("Define truth before prediction", "先定真值，再做预测")}</b>
              <dl>
                <dt>{t("Ordered", "有序")}</dt>
                <dd>
                  <code>d &gt; 0</code>
                </dd>
                <dt>{t("Unordered", "无序")}</dt>
                <dd>
                  <code>|d| &gt; 0.5</code>
                </dd>
                <dt>{t("Seeds", "种子")}</dt>
                <dd>
                  <code>{trace.plan.seeds.join(" · ")}</code>
                </dd>
              </dl>
              </div>
            </div>
          </section>
          <section className="zone lilac">
            <div className="case-rail">
            <PanelTitle icon="evidence">{t("03 · Evidence", "03 · 实测证据")}</PanelTitle>
            <p className="case-note">
              <code>{trace.issueId} → {trace.evidence.id}</code><br />{t("Mean test error ↓", "平均测试错误率 ↓")}
            </p>
            </div>
            <div className="case-paper">
              <table>
                <thead>
                  <tr>
                    <th>{t("Condition", "条件")}</th>
                    <th>{t("Continuous", "连续")}</th>
                    <th>{t("Quantized", "量化")}</th>
                  </tr>
                </thead>
                <tbody>
                  {["ordered", "unordered"].map((scope) => (
                    <EvidenceGroup key={scope} scope={scope} />
                  ))}
                </tbody>
              </table>
            </div>
            <p className="case-finding">
              <code>{t("Unordered · quantized − continuous", "无序条件 · 量化减连续")}</code>
              <b>{t("+5.50 pp at low noise", "低噪声 +5.50 个百分点")}</b>
              <b>{t("−3.25 pp at high noise", "高噪声 −3.25 个百分点")}</b>
              <strong>{t("No universal winner.", "不存在普遍优势。")}</strong>{" "}
              {t(
                "On unordered pairs, continuous wins at low noise; quantized wins at high noise. This is a toy comparison, not a guarantee.",
                "无序对中，低噪声时连续表示更好，高噪声时分桶更好。模拟比较不能推出理论保证。",
              )}
            </p>
          </section>
          <ShowcaseReply />
        </div>
        <div className="case-foot">
          <span>
            {t("Synthetic data · R2 blocked at 10,550 / 9,500 characters · No Critic review or post",
              "模拟数据 · R2 因超长被拦截（10,550 / 9,500 字符）· 未审校，未发帖")}
          </span>
          <a href={recordUrl} download="research-showcase.json">
            {t("Download source record", "下载来源记录")}
          </a>
        </div>
      </div>
      <details className="showcase-transcript">
        <summary>
          {t(
            "Read the full locked design",
            "展开完整锁定方案",
          )}
        </summary>
        <h3>
          {trace.plan.key} · {t("Planner output", "规划器输出")}
        </h3>
        <p lang="en">{trace.plan.design}</p>
      </details>
    </section>
  );
}

function EvidenceGroup({ scope }: { scope: string }) {
  const t = useText();
  return (
    <>
      {["low", "high"].map((noise) => {
        const means = trace.plan.arms.map(
          (arm) =>
            trace.evidence.cells.find(
              (c) => c.variable === scope + "_" + noise + "_noise" && c.baseline === arm,
            )!.mean,
        );
        return (
          <tr key={noise}>
            <th scope="row">
              {scope === "ordered" ? t("Ordered", "有序") : t("Unordered", "无序")} · {noise === "low" ? t("low noise", "低噪声") : t("high noise", "高噪声")}
            </th>
            {means.map((mean, i) => (
              <td key={i} className={mean === Math.min(...means) ? "case-best" : undefined}>
                {(mean * 100).toFixed(2)}%
              </td>
            ))}
          </tr>
        );
      })}
    </>
  );
}
