import { ArrowRight, BookOpen, Braces, ChevronDown, Github, Play } from "lucide-react";
import { useText } from "../../data/i18n";
import { bibtex, site, source } from "../../data/site";
import { Diagram } from "../ArchitectureSection";
import { FigureIcon } from "../FigureIcon";
import { FrameworkSection } from "../FrameworkSection";
import { CopyButton } from "../Controls";
import { QuickstartCard } from "../QuickstartCard";
import { Roadmap } from "../Roadmap";
import { Contrast, Mechanism } from "./Mechanism";
import { ResearchShowcase } from "./ResearchShowcase";
import "../../styles/project.css";

function Hero() {
  const t = useText();
  return (
    <section className="project-hero" id="overview">
      <h1>RebuttalFlow</h1>
      <p className="tagline">
        {t(
          "From reviewer comments to replies you can defend.",
          "从审稿意见，到经得起核查的学术回复。",
        )}
      </p>
      <p className="positioning">
        {t(
          "A file-first research workflow harness. Trace each claim to the review, protocol and run.",
          "以文件为事实源的科研工作流框架。每个主张，都能追溯到审稿原话、协议与运行记录。",
        )}
      </p>
      <div className="byline">
        <strong>{t("Zhoujun Ye & Contributors", "Zhoujun Ye 与贡献者")}</strong>
        <span>MIT</span>
        <span>Python 3.11+</span>
        <span>{t("Agent-agnostic", "独立于 Agent")}</span>
      </div>
      <div className="hero-resources">
        <a className="resource primary-resource" href="#studio">
          <Play fill="currentColor" />
          {t("Interactive Studio", "交互工作台")}
        </a>
        <a className="resource" href={site.repository}>
          <Github />
          GitHub
        </a>
        <a className="resource" href="./review-demo.html">
          <BookOpen />
          {t("Advisor review demo", "导师批注示例")}
        </a>
        <a className="resource" href={source("docs/cli-guide.md")}>
          <BookOpen />
          {t("CLI Guide", "CLI 指南")}
        </a>
        <a className="resource" href="#cite">
          <Braces />
          BibTeX
        </a>
      </div>
    </section>
  );
}

function StudioPreview() {
  const t = useText();
  const nodes = [
    ["review", t("Review", "审稿")],
    ["confirm", t("Confirm", "确认")],
    ["evidence", t("Test", "验证")],
    ["audit", t("Audit", "审计")],
  ] as const;
  return (
    <section>
      <h2>{t("Interactive Workflow Studio", "交互工作台")}</h2>
      <div className="portal">
        <div>
          <small>{t("Offline Simulation Fixture", "离线模拟样例")}</small>
          <p>{t(
            "Run the eight-node pipeline. Stop at both human gates or inject a fault before approval.",
            "运行八节点流水线。在两道人审门暂停，或在审批前注入故障。",
          )}</p>
          <a className="portal-link" href="#studio">
            {t("Open interactive Studio", "打开交互工作台")}<ArrowRight />
          </a>
        </div>
        <div>
          <ol className="portal-nodes">
            {nodes.map(([icon, name]) => (
              <li key={icon}><FigureIcon name={icon} /><b>{name}</b></li>
            ))}
          </ol>
          <code>FI-07 / FI-09 / FI-10 · events.jsonl</code>
        </div>
      </div>
    </section>
  );
}

const tree = `.rebuttal/
├─ state/events.jsonl
├─ tasks/<id>/task_spec.yaml
├─ runs/
├─ evidence/
├─ drafts/
└─ approvals/`;

function FileFirst() {
  const t = useText();
  const invariants = [
    [
      "agent",
      t("External agents propose", "外部 Agent 提案"),
      t(
        "Read-only context in; structured proposals out. No embedded LLM SDK.",
        "读取上下文，交回结构化提案；不内嵌 LLM SDK。",
      ),
    ],
    [
      "controller",
      t("One state writer", "唯一状态写入者"),
      t(
        "Only the Python Controller locks and atomically replaces state.",
        "只有 Python Controller 能持锁原子写入状态。",
      ),
    ],
    [
      "ledger",
      t("Replayable ledger", "可重建账本"),
      t(
        "Rebuild a lost snapshot from append-only events.jsonl.",
        "从只追加的 events.jsonl 重建丢失的快照。",
      ),
    ],
    [
      "publisher",
      t("Credentials stay isolated", "凭证隔离"),
      t(
        "Change one character and the approval no longer matches.",
        "正文改动一个字符，原审批即不再匹配。",
      ),
    ],
  ] as const;
  return (
    <section>
      <h2>{t("File-first, by design", "以文件为事实源")}</h2>
      <div className="zone sand">
        <div className="invariants">
          <pre>{tree}</pre>
          <dl>
            {invariants.map(([icon, title, detail]) => (
              <div key={icon}>
                <FigureIcon name={icon} />
                <dt>{title}</dt>
                <dd>{detail}</dd>
              </div>
            ))}
          </dl>
        </div>
        <details className="package-map">
          <summary>
            <ChevronDown size={16} />
            {t("Layer 0–5 package dependencies", "Layer 0–5 软件包依赖图")}
          </summary>
          <div className="arch">
            <Diagram />
            <Diagram compact />
          </div>
        </details>
      </div>
    </section>
  );
}

export function ProjectPage() {
  const t = useText();
  return (
    <div className="project-page">
      <Hero />
      <FrameworkSection />
      <Contrast />
      <Mechanism />
      <ResearchShowcase />
      <StudioPreview />
      <FileFirst />
      <QuickstartCard />
      <Roadmap />
      <section id="cite">
        <h2>{t("Cite RebuttalFlow", "引用 RebuttalFlow")}</h2>
        <div className="citation">
          <div>
            <b>BibTeX</b>
            <CopyButton text={bibtex} name={t("Copy BibTeX", "复制 BibTeX")} />
          </div>
          <pre>
            <code>{bibtex}</code>
          </pre>
        </div>
      </section>
    </div>
  );
}
