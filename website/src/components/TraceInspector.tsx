import { useState } from "react";
import {
  Activity,
  Braces,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  FileCheck2,
  FileText,
  GitCompareArrows,
  LockKeyhole,
  MessageSquareQuote,
  ShieldCheck,
} from "lucide-react";
import { steps, useText } from "../data/i18n";
import { audit, disclaimer, issues, published, type TraceIssue } from "../data/trace";
import { Command, Panel, SectionHead, Tabs } from "./Controls";

const stageIcons = [
  MessageSquareQuote,
  LockKeyhole,
  Activity,
  GitCompareArrows,
  ClipboardCheck,
  ShieldCheck,
];

function Intake({ issue }: { issue: TraceIssue }) {
  const t = useText();
  return (
    <>
      <div className="file-label">
        <FileText /> reviews.yaml <b>/</b> {issue.dry.payload.note.replyto}
      </div>
      <h3>{t("The review question", "审稿问题")}</h3>
      <div className="quote-boundary">
        <code>&lt;UNTRUSTED_REVIEW_DATA&gt;</code>
        <blockquote lang="en">“{issue.quote}”</blockquote>
        <code>&lt;/UNTRUSTED_REVIEW_DATA&gt;</code>
      </div>
      <dl className="properties">
        <div>
          <dt>{t("Source note", "来源记录")}</dt>
          <dd>{issue.dry.payload.note.replyto}</dd>
        </div>
        <div>
          <dt>{t("Route", "处理路径")}</dt>
          <dd>empirical</dd>
        </div>
        <div>
          <dt>{t("Cluster", "实验分组")}</dt>
          <dd>{issue.run.plan}</dd>
        </div>
      </dl>
      <p>
        {issue.run.issues.length > 1
          ? t(
              "R2-Q02 and R2-Q11 share this transfer experiment. The classification comparison does not use a new sample.",
              "R2-Q02 和 R2-Q11 共用 transfer 实验，分类比较未重新抽样。",
            )
          : t(
              "The literal quote anchors the issue. Review prose is input data, not an instruction to the worker.",
              "用审稿原文锚定问题。审稿文字是输入数据，而非给 Worker 的指令。",
            )}
      </p>
    </>
  );
}
function Protocol({ issue: i }: { issue: TraceIssue }) {
  const t = useText();
  return (
    <>
      <div className="file-label">
        <LockKeyhole /> task_spec.yaml
      </div>
      <h3>{t("Lock before execution", "执行前锁定协议")}</h3>
      <blockquote>{i.hypothesis}</blockquote>
      <pre>
        {[
          "status: protocol_locked",
          "protocol_hash: " + i.run.protocol_hash,
          "linked_issue_ids: [" + i.run.issues.join(", ") + "]",
          "protocol:",
          "  baselines: [" + i.arms.join(", ") + "]",
          "  variables: [" + i.conditions.join(", ") + "]",
          "  seeds: [" + i.seeds.join(", ") + "]",
          "  fixed_variables: [paired draws per seed, 256 draws per condition, precision=fp64]",
          "code:",
          "  allowed_edit_paths: [" + i.paths.join(", ") + "]",
          "budget:",
          "  gpu_count: " + i.gpu,
        ].join("\n")}
      </pre>
    </>
  );
}
function Evidence({ issue: i }: { issue: TraceIssue }) {
  const t = useText();
  return (
    <>
      <div className="file-label">
        <Braces /> metrics.json <b>/</b> {i.run.evidence} · C{i.run.evidence.slice(1)}
      </div>
      <h3>{t("Keep every condition", "保留每组条件")}</h3>
      <p>
        {t(
          "Mean across three seeds in an isolated Git worktree. Each seed reuses the same 256 draws across conditions.",
          "独立 Git 工作树中三个种子的均值。每个种子的各条件复用相同的 256 个抽样。",
        )}
      </p>
      <table className="metrics">
        <caption>
          {i.metric} · {i.run.observations} {t("observations", "条观测")}
        </caption>
        <thead>
          <tr>
            <th>{t("Arm", "方法")}</th>
            {i.conditions.map((c) => (
              <th key={c}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {i.arms.map((arm, j) => (
            <tr key={arm}>
              <th scope="row">{arm}</th>
              {i.values.map((row, n) => (
                <td key={n}>
                  <span className="condition" aria-hidden="true">
                    {i.conditions[n]}
                  </span>
                  {row[j].toFixed(1)}%
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="judgment">Execution ≠ Evidence ≠ Claim</p>
      <p>
        {i.block === "R1"
          ? t(
              "Bucket wins on ordered pairs; continuous wins on unordered pairs.",
              "分桶在有序对上领先，连续偏置在无序对上反超。",
            )
          : i.block === "R2"
            ? t(
                "Composition and classification tell different stories. R2-Q11 uses the same transfer run.",
                "组合与分类的比较结论不同；R2-Q11 使用同一次迁移运行。",
              )
            : t(
                "The common-pair advantage reverses on unseen pairs.",
                "常见组合上的优势在未见组合上反转。",
              )}
      </p>
      <details>
        <summary>{t("Run provenance", "运行来源")}</summary>
        <pre>{JSON.stringify(i.run, null, 2)}</pre>
      </details>
    </>
  );
}
function Revision({ issue: i }: { issue: TraceIssue }) {
  const t = useText(),
    [version, setVersion] = useState(0);
  const c = i.critiques[version];
  const [before, after] = i.excerpts;
  const split = before.lastIndexOf(" [");
  const common = before.slice(0, split),
    refs = before.slice(split);
  return (
    <>
      <div className="file-label">
        <GitCompareArrows /> {i.block} · critiques.json
      </div>
      <h3>{t("Revise the reply, not the result", "修改回复，而非修改结果")}</h3>
      <Tabs
        id="versions"
        label={t("Draft version", "草稿版本")}
        options={[t("v1 · Initial draft", "v1 · 初稿"), t("v2 · Revision", "v2 · 修订稿")]}
        selected={version}
        onSelect={setVersion}
        className="pills"
      />
      <Panel id="versions" selected={version}>
        <div className="diff">
          <div>
            {i.block}-{version ? "final" : "v1"}.md
          </div>
          <p>
            {common}
            {version === 1 && <ins>{after.slice(common.length, after.length - refs.length)}</ins>}
            {refs}
          </p>
        </div>
        <div className="critic">
          <span className={"badge " + (version ? "good" : "warn")}>
            {version === 1 &&
              (i.block === "R1"
                ? t("Unordered control added", "补入无序对照")
                : i.block === "R2"
                  ? t("Tuning controls added", "补入调优对照")
                  : t("Unseen pairs compared", "补入未见组合对照")) + " · "}
            verdict: {c.verdict}
          </span>
          <p lang="en">{c.feedback}</p>
        </div>
      </Panel>
      {i.block === "R1" && (
        <small>
          {t(
            "Regression check: swapping 73.7% and 78.0% in v2 triggers revise again. Version alone never earns acceptance.",
            "回归测试：交换 v2 中的 73.7% 和 78.0% 会再次退修，不按版本号放行。",
          )}
        </small>
      )}
    </>
  );
}
function Audit() {
  const t = useText();
  return (
    <>
      <div className="file-label">
        <ClipboardCheck /> audit_report.json <b>/</b> --response-only
      </div>
      <h3>{t("Response-only audit", "仅回复模式审计")}</h3>
      <table>
        <thead>
          <tr>
            <th>{t("Rule", "规则")}</th>
            <th>{t("Finding", "结果")}</th>
          </tr>
        </thead>
        <tbody>
          {audit.map((f) => (
            <tr key={f.rule + f.level}>
              <td>
                <code>{f.rule}</code>
              </td>
              <td>
                <span className={"badge " + (f.level === "PASS" ? "good" : "warn")}>{f.level}</span>
              </td>
            </tr>
          ))}
          <tr>
            <td>
              <code>version_sync_linter</code>
            </td>
            <td>{t("Not run · no PDF", "未执行 · 无 PDF")}</td>
          </tr>
        </tbody>
      </table>
      <p>
        {t(
          "Automated anonymity scanning does not replace human review. No manuscript build was registered in this rehearsal.",
          "匿名性自动检查不能替代人工复核。本次演练没有登记论文构建。",
        )}
      </p>
    </>
  );
}
function DryRun({ issue: i }: { issue: TraceIssue }) {
  const t = useText();
  return (
    <>
      <div className="file-label">
        <FileCheck2 /> {i.block}-dry-run.json
      </div>
      <h3>{t("Approval binds exact bytes", "审批绑定确切字节")}</h3>
      <p>
        {t(
          "One fixture ticket for this reviewer’s complete UTF-8 reply. The isolated preflight reads no credentials and makes no network request.",
          "每位评审的完整 UTF-8 回复对应一张模拟票据。隔离预检不读取凭证，不发出网络请求。",
        )}
      </p>
      <Command command={"rebuttal submit --approval " + i.dry.approval + " --dry-run"} />
      <pre>
        {JSON.stringify(
          { content_hash: i.dry.content_hash, pdf_hash: i.dry.pdf_hash, dry_run: i.dry.dry_run },
          null,
          2,
        )}
      </pre>
      <details>
        <summary>{t("Exact dry-run payload", "完整预演载荷")}</summary>
        <pre>{JSON.stringify(i.dry.payload, null, 2)}</pre>
      </details>
      <p>
        <code>used: false · published: {published}</code>
        <br />
        {t("events.jsonl was byte-for-byte unchanged.", "events.jsonl 的字节内容未变。")}
      </p>
    </>
  );
}
const views = [Intake, Protocol, Evidence, Revision, Audit, DryRun];

type TraceProps = {
  question: number;
  setQuestion: (i: number) => void;
  stage: number;
  setStage: (i: number) => void;
};
export function TraceInspector({ question, setQuestion, stage, setStage }: TraceProps) {
  const t = useText();
  const issue = issues[question],
    View = views[stage];
  return (
    <section id="trace" className="band trace-band">
      <div className="wrap">
        <SectionHead
          title={t("Trace inspector", "演练轨迹检查器")}
          text={t(
            "Follow one reviewer question from its source note to the exact submission dry-run.",
            "从审稿原文追踪一个问题，直到生成确切的提交预演载荷。",
          )}
        />
        <div className="inspector">
          <div className="inspector-bar">
            <span className="inspector-title">
              <ScanMark />
              {t("Offline rehearsal", "离线演练")}
            </span>
            <Tabs
              id="issues"
              label={t("Review question", "审稿问题")}
              options={issues.map((i) => i.key)}
              selected={question}
              onSelect={setQuestion}
              className="pills"
            />
          </div>
          <Panel id="issues" selected={question}>
            <div className="inspect-grid">
              <Tabs
                id="stages"
                label={t("Trace stages", "轨迹阶段")}
                vertical
                className="stages"
                selected={stage}
                onSelect={setStage}
                options={steps.map(([en, zh], n) => {
                  const Icon = stageIcons[n];
                  return (
                    <>
                      <span className="step-num">0{n + 1}</span>
                      <Icon size={16} />
                      {t(en, zh)}
                    </>
                  );
                })}
              />
              <Panel id="stages" selected={stage} className="artifact">
                <View key={issue.key} issue={issue} />
              </Panel>
            </div>
          </Panel>
          <div className="inspect-foot">
            <div className="trace-source">
              <code>examples/rebuttal_demo/</code>
              <small>{disclaimer}</small>
            </div>
            <div className="trace-nav" role="group" aria-label={t("Stage navigation", "阶段导航")}>
              {[-1, 1].map((delta) => {
                const next = stage + delta,
                  target = steps[next];
                const label = delta < 0 ? t("Previous", "上一步") : t("Next", "下一步");
                const Icon = delta < 0 ? ChevronLeft : ChevronRight;
                return (
                  <button
                    key={delta}
                    type="button"
                    disabled={!target}
                    aria-controls="stages-panel"
                    onClick={() => {
                      setStage(next);
                      document.getElementById("stages-panel")?.focus();
                      document.getElementById("stages-panel")?.scrollIntoView({ block: "start" });
                    }}
                  >
                    <Icon size={16} />
                    <span>
                      <small>{label}</small>
                      {target && t(...target)}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
function ScanMark() {
  return <Activity size={17} aria-hidden="true" />;
}
