import { ArrowUpRight, Layers3, Network } from "lucide-react";
import { useText } from "../data/i18n";
import { Diagram } from "./ArchitectureSection";
import { FigureIcon } from "./FigureIcon";

const figure = new URL("../../../docs/assets/rebuttalflow-architecture.png", import.meta.url).href;

export function FrameworkSection() {
  const t = useText();
  const notes = [
    [
      "agent",
      t("Agents propose. The controller writes.", "Agent 提议，控制器写入。"),
      t(
        "Read-only context goes out; a structured proposal comes back through the adapter.",
        "适配器发出只读上下文，收回结构化提案。",
      ),
    ],
    [
      "evidence",
      t("Execution ≠ evidence ≠ claim", "执行成功 ≠ 证据有效 ≠ 主张成立"),
      t(
        "Check the locked protocol and seed coverage before deciding what a run supports.",
        "先核对锁定协议与种子覆盖，再判断运行结果支持哪项主张。",
      ),
    ],
    [
      "ledger",
      t("One ledger, replayable state", "一份日志，可重建状态"),
      t(
        "Append events under a file lock. If a snapshot is lost, rebuild it from the log.",
        "持锁追加事件；快照丢失时，从日志重建。",
      ),
    ],
  ] as const;
  return (
    <section id="architecture" className="lower">
      <div className="section-title">
        <Network />
        <h2>{t("Inside the harness", "框架内部")}</h2>
      </div>
      <div className="framework-spread">
        <figure>
          <a href={figure} aria-label={t("Open full-size framework figure", "打开完整尺寸框架图")}>
            <img
              src={figure}
              loading="lazy"
              width="2490"
              height="1294"
              alt={t(
                "External agents propose work; confirmed issues route to clarification, revision, or testing. Validated evidence feeds drafting and audit before human approval.",
                "外部 Agent 提交提案；确认后的问题分流至澄清、修稿或实验。验证后的证据进入撰写与审计，最后由人工审批。",
              )}
            />
          </a>
          <figcaption>
            <span>{t("RebuttalFlow framework", "RebuttalFlow 框架图")}</span>
            <a href={figure}>
              {t("View full size", "查看大图")} <ArrowUpRight size={14} />
            </a>
          </figcaption>
        </figure>
        <div className="framework-notes">
          {notes.map(([icon, title, detail]) => (
            <article key={icon}>
              <FigureIcon name={icon} />
              <div>
                <h3>{title}</h3>
                <p>{detail}</p>
              </div>
            </article>
          ))}
        </div>
      </div>
      <details className="package-map">
        <summary>
          <Layers3 size={16} />
          {t("Package dependencies", "软件包依赖图")}
        </summary>
        <div className="arch">
          <Diagram />
          <Diagram compact />
        </div>
      </details>
    </section>
  );
}
