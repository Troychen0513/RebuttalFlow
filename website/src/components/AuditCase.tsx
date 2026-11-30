import { ArrowDown, ArrowUpRight, CircleAlert, CircleCheck, CircleX, ListChecks } from "lucide-react";
import report from "../data/audit-case.json";
import { useText, type Pair } from "../data/i18n";
import { source } from "../data/site";
import { Command, Panel, Tabs } from "./Controls";
import "../styles/audit-case.css";

const verdicts = {
  supported: { Icon: CircleCheck, label: ["Supported", "有支持"] },
  contradicted: { Icon: CircleX, label: ["Contradicted", "有反例"] },
  insufficient: { Icon: CircleAlert, label: ["Insufficient", "证据不足"] },
} as const;

const claims: Record<string, { label: Pair; zh: string }> = {
  C1: {
    label: ["ImageNet gain", "ImageNet 表现"],
    zh: "在 ImageNet 上，Noise2Same 报告的 PSNR 高于 Noise2Self-Donut。",
  },
  C2: {
    label: ["All conditions", "所有条件"],
    zh: "在表 3 报告的每个条件下，Noise2Same 都优于 Noise2Self-Donut。",
  },
  C3: {
    label: ["SIDD gain", "SIDD 表现"],
    zh: "在 SIDD 上，Noise2Same 也优于 Noise2Self-Donut。",
  },
};

const command = [
  "CASE=examples/public_evidence_audit",
  'rebuttal draft evidence-audit --reviews "$CASE/reviews.yaml" \\',
  '  --results "$CASE/results.yaml" --draft "$CASE/draft.yaml"',
].join("\n");

export const counterexampleClaimIndex = Math.max(
  0,
  report.claims.findIndex((claim) => claim.verdict === "contradicted"),
);
const counterexample = report.claims[counterexampleClaimIndex].checks.find(
  (check) => check.verdict === "contradicted",
);

function Status({ verdict }: { verdict: string }) {
  const t = useText();
  const mark = verdicts[verdict as keyof typeof verdicts];
  if (!mark) return null;
  const { Icon, label } = mark;
  return (
    <span className="audit-verdict" data-verdict={verdict}>
      <Icon size={15} aria-hidden="true" />
      {t(label[0], label[1])}
    </span>
  );
}

function publicUrl(provenance: string | null) {
  return provenance?.match(/https:\/\/\S+$/)?.[0];
}

export function AuditHighlight({ onActivate }: { onActivate: () => void }) {
  const t = useText();
  if (!counterexample) return null;
  const { condition, metric, unit, observed, reference, check } = counterexample;
  return (
    <section className="audit-highlight" aria-labelledby="audit-highlight-heading">
      <div>
        <p className="audit-highlight-kicker">
          <CircleX size={14} aria-hidden="true" />
          {t("Public case · Counterexample", "公开案例 · 反例")}
        </p>
        <h2 id="audit-highlight-heading">
          {t(`${check.method} trails on ${condition}`, `${check.method} 在 ${condition} 上落后`)}
        </h2>
      </div>
      <dl className="audit-highlight-values" aria-label={`${metric} (${unit})`}>
        <div>
          <dt>{check.method}</dt>
          <dd>{observed} {unit}</dd>
        </div>
        <div>
          <dt>{check.baseline}</dt>
          <dd>{reference} {unit}</dd>
        </div>
      </dl>
      <a href="#evidence-audit" className="audit-link" onClick={onActivate}>
        {t("View counterexample", "查看反例")}
        <ArrowDown size={15} aria-hidden="true" />
      </a>
    </section>
  );
}

export function AuditCase({ selected, select }: { selected: number; select: (index: number) => void }) {
  const t = useText();
  const claim = report.claims[selected];
  const firstCheck = claim.checks[0];
  const reviews = report.reviews.filter((review) => claim.review_ids.includes(review.id));
  return (
    <section id="evidence-audit" className="lower audit-case" aria-labelledby="audit-heading">
      <div className="audit-case-head">
        <div>
          <div className="section-title">
            <ListChecks aria-hidden="true" />
            <h2 id="audit-heading">{t("Reply evidence audit", "回复证据审计")}</h2>
          </div>
          <p>
            <strong>Noise2Same</strong> <span>(NeurIPS 2020)</span>
          </p>
        </div>
        <a className="audit-link" href={source("examples/public_evidence_audit/README.md")}>
          {t("Case files", "案例文件")}
          <ArrowUpRight size={15} aria-hidden="true" />
        </a>
      </div>
      <p className="audit-note">
        {t(
          "Public reviews and published results. The sample draft was written for this audit; it is not the authors’ reply.",
          "审稿和结果均来自公开来源；草稿是为本次审计编写的示例，并非论文作者的回复。",
        )}
      </p>
      <Tabs
        id="audit-claims"
        options={report.claims.map((row) => (
          <>
            <span className="audit-tab-name">
              <code>{row.id}</code> <b>{t(...(claims[row.id]?.label ?? [row.id, row.id]))}</b>
            </span>
            <Status verdict={row.verdict} />
          </>
        ))}
        label={t("Claims in the sample draft", "示例草稿中的主张")}
        selected={selected}
        onSelect={select}
      />
      <Panel id="audit-claims" selected={selected}>
        <blockquote className="audit-quote">
          {t(claim.quote, claims[claim.id]?.zh ?? claim.quote)}
        </blockquote>
        <div className="audit-detail">
          <div className="audit-observations">
            <table className="audit-case-table">
              <caption>
                {firstCheck.metric} ({firstCheck.unit})
              </caption>
              <thead>
                <tr>
                  <th scope="col">{t("Condition", "条件")}</th>
                  <th scope="col">{firstCheck.check.method}</th>
                  <th scope="col">{firstCheck.check.baseline ?? t("Reference", "对照")}</th>
                  <th scope="col">{t("Verdict", "判定")}</th>
                </tr>
              </thead>
              <tbody>
                {claim.checks.map((row) => (
                  <tr key={row.condition} data-verdict={row.verdict}>
                    <th scope="row">{row.condition}</th>
                    <td>{row.observed ?? "–"}</td>
                    <td>{row.reference ?? "–"}</td>
                    <td>
                      <Status verdict={row.verdict} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {claim.checks.some((row) => row.reason) && (
              <p className="audit-note">{t("Not in the imported table.", "导入表格未包含该条件。")}</p>
            )}
            <a className="audit-link" href={publicUrl(firstCheck.source)}>
              {t("Published paper, Table 3", "发表论文，表 3")}
              <ArrowUpRight size={15} aria-hidden="true" />
            </a>
          </div>
          <aside className="audit-review" aria-label={t("Review excerpts", "审稿摘录")}>
            <h3>{t("Review excerpt", "审稿摘录")}</h3>
            {reviews.map((review) => (
              <div key={review.id}>
                <blockquote lang="en">{review.excerpt}</blockquote>
                <a className="audit-link" href={publicUrl(review.source)}>
                  {t("Public reviews", "公开评审")} ({review.id})
                  <ArrowUpRight size={15} aria-hidden="true" />
                </a>
              </div>
            ))}
          </aside>
        </div>
      </Panel>
      <div className="audit-cli">
        <div>
          <h3>{t("Reproduce the audit locally", "在本地复跑审计")}</h3>
          <a
            className="audit-link"
            href={source("docs/cli-guide.md#audit-a-draft-against-existing-results")}
          >
            {t("CLI guide", "CLI 指南")}
            <ArrowUpRight size={15} aria-hidden="true" />
          </a>
        </div>
        <Command command={command} />
      </div>
    </section>
  );
}
