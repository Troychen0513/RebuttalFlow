import { Maximize2 } from "lucide-react";
import { useText } from "../data/i18n";
import { FigureIcon } from "./FigureIcon";

const figure = new URL("../../../docs/assets/rebuttalflow-architecture.png", import.meta.url).href;

export function FrameworkSection() {
  const t = useText();
  const keys = [
    ["triage", t("Triage", "分流"), t("Keep the quote. Choose a route.", "保留原话，确认分流。")],
    [
      "evidence",
      t("Evidence", "证据"),
      t("Lock the test. Check the claim.", "锁定协议，核对主张。"),
    ],
    [
      "publisher",
      t("Audit & gate", "审校与审批"),
      t("Revise, then sign the exact text.", "退修复核，按正文签批。"),
    ],
  ] as const;
  return (
    <figure className="teaser" id="architecture">
      <figcaption>
        <span>
          <b>{t("Fig. 1", "图 1")}</b> {t("RebuttalFlow architecture", "RebuttalFlow 架构")}
        </span>
        <a href={figure} target="_blank" rel="noreferrer">
          <Maximize2 size={15} /> {t("Full size", "原图")}
        </a>
      </figcaption>
      <a
        className="figure-sheet"
        href={figure}
        target="_blank"
        rel="noreferrer"
        aria-label={t("Open full-size framework figure", "打开完整尺寸框架图")}
      >
        <img
          src={figure}
          width="4980"
          height="2588"
          fetchPriority="high"
          alt={t(
            "Review quotes branch into clarification, edits or locked experiments. Validated evidence enters an Author–Critic loop before hash-bound approval.",
            "审稿原话分流至澄清、修稿或锁定实验；验证后的证据进入撰写退修环，最后按正文哈希审批。",
          )}
        />
      </a>
      <ol className="reading-key">
        {keys.map(([icon, title, hint], i) => (
          <li key={icon}>
            <FigureIcon name={icon} />
            <div>
              <strong>
                {i + 1}. {title}
              </strong>
              <span>{hint}</span>
            </div>
          </li>
        ))}
      </ol>
    </figure>
  );
}
