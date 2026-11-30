import { BookOpen, Fingerprint, GitBranch, ScanLine } from "lucide-react";
import { heroDeck, useText } from "../data/i18n";
import { disclaimer, issues, issueCount, runCount, observations } from "../data/trace";
import { site } from "../data/site";
import { Command } from "./Controls";

type PlotProps = { inspectEvidence: () => void };

function PairedPlot({ inspectEvidence }: PlotProps) {
  const t = useText(),
    issue = issues[0];
  const tracks = ["bucket", "continuous"].map((name, i) => ({
    name,
    color: i ? "#475569" : "#1D4ED8",
    values: issue.values.map((row) => row[issue.arms.indexOf(name)]),
  }));
  const y = (v: number) => 185 - (v - 70) * 10;
  const ordered = 118;
  return (
    <figure className="plot">
      <figcaption>
        <span>
          <GitBranch size={15} /> {issue.key} <b>/</b> {issue.run.plan}
        </span>
        <span>{t("Paired controls", "配对对照")}</span>
      </figcaption>
      <svg
        viewBox="0 0 440 220"
        role="img"
        aria-label={t(
          "Bucket accuracy exceeds continuous on ordered pairs but falls below it on unordered pairs.",
          "分桶准确率在有序组领先，在无序组落后。",
        )}
      >
        <defs>
          <pattern id="dots" width="10" height="10" patternUnits="userSpaceOnUse">
            <circle cx="1" cy="1" r=".8" fill="#c4cdd9" />
          </pattern>
        </defs>
        <rect x="50" y="32" width="340" height="153" fill="url(#dots)" />
        {[70, 75, 80, 85].map((v) => (
          <g key={v}>
            <line x1="50" x2="390" y1={y(v)} y2={y(v)} stroke="#d1dae4" />
            <text x="40" y={y(v) + 4} textAnchor="end">
              {v}%
            </text>
          </g>
        ))}
        {[ordered, 340].map((x) => (
          <line key={x} x1={x} x2={x} y1="32" y2="185" stroke="#b8c5d5" strokeDasharray="3 4" />
        ))}
        {tracks.map(({ name, color, values: [a, b] }, i) => (
          <g key={name} fill={color}>
            <path
              d={`M${ordered} ${y(a)} L340 ${y(b)}`}
              stroke={color}
              strokeWidth={i ? 2.4 : 3.5}
              strokeDasharray={i ? "6 4" : undefined}
            />
            {[a, b].map((v, j) => (
              <g key={j}>
                <circle
                  cx={j ? 340 : ordered}
                  cy={y(v)}
                  r="5"
                  fill={i ? "white" : color}
                  stroke={color}
                  strokeWidth="2.5"
                />
                <text
                  className="plot-value"
                  x={j ? 348 : ordered + 8}
                  y={y(v) + (j === i ? -12 : 22)}
                  textAnchor="start"
                >
                  {v.toFixed(1)}%
                </text>
              </g>
            ))}
          </g>
        ))}
        <text x={ordered} y="207" textAnchor="middle">
          ordered
        </text>
        <text x="340" y="207" textAnchor="middle">
          unordered
        </text>
      </svg>
      <div className="legend">
        <span>
          <i />
          bucket
        </span>
        <span>
          <i />
          continuous
        </span>
      </div>
      <small>{disclaimer}</small>
      <a className="plot-link" href="#trace" onClick={inspectEvidence}>
        <ScanLine size={14} /> {t("Inspect R1-Q01 evidence", "查看 R1-Q01 证据")}
      </a>
    </figure>
  );
}

export function Hero({ inspectEvidence }: PlotProps) {
  const t = useText();
  return (
    <section className="hero wrap" id="top">
      <div className="hero-layout">
        <div className="intro">
          <div className="edition">
            <span /> {t("File-first research harness", "文件优先的科研框架")} <b>v{site.version}</b>
          </div>
          <h1>RebuttalFlow</h1>
          <p className="deck">{t(...heroDeck)}</p>
          <p>
            {t(
              "Coordinate Claude Code and Codex from outside the agent. Lock the protocol, keep the counterexample, and audit the exact reply before a human approves it.",
              "在 Agent 外部调度 Claude Code 和 Codex。先锁定协议，保留反例，再审计将交给人工审批的确切回复。",
            )}
          </p>
          <Command command={site.offline} />
          <div className="hero-actions">
            <a className="primary" href="#trace">
              <ScanLine size={17} />
              {t("Inspect the live trace", "查看演练轨迹")}
            </a>
            <a href="#quickstart">
              <BookOpen size={16} />
              {t("Quickstart", "快速开始")}
            </a>
          </div>
        </div>
        <PairedPlot inspectEvidence={inspectEvidence} />
      </div>
      <div className="facts">
        <div>
          <strong>0</strong>
          <span>{t("Embedded LLM SDKs", "内嵌 LLM SDK")}</span>
        </div>
        <div>
          <strong>
            {issueCount} → {runCount} → {observations}
          </strong>
          <span>
            {t(
              "Issues → locked protocols → observations (offline)",
              "问题 → 锁定协议 → 观测（离线）",
            )}
          </span>
        </div>
        <div>
          <strong>Layer 0–5</strong>
          <span>{t("AST-enforced dependency DAG", "AST 强制检查分层依赖")}</span>
        </div>
        <div>
          <strong>
            <Fingerprint size={23} /> publisher/
          </strong>
          <span>{t("Air-gapped publishing boundary", "独立隔离的发布边界")}</span>
        </div>
      </div>
    </section>
  );
}
