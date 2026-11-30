import { Blocks, Layers3, GitCompareArrows, Database } from "lucide-react";
import { useText } from "../data/i18n";
import { Diagram } from "./ArchitectureSection";
export function BentoSection() {
  const t = useText();
  return (
    <section id="architecture" className="lower">
      <div className="section-title">
        <Layers3 />
        <h2>{t("Inside the harness", "框架内部")}</h2>
      </div>
      <div className="bento">
        <article>
          <Blocks />
          <h3>{t("Agent-agnostic orchestration", "与 Agent 解耦的编排")}</h3>
          <p>
            {t(
              "Workers propose changes. The controller alone advances the workflow.",
              "Worker 提议变更，只有 Controller 能推进工作流。",
            )}
          </p>
          <div className="chips">
            {["Claude Code", "Codex", "Mock", "Manual"].map((x) => (
              <code key={x}>{x}</code>
            ))}
          </div>
          <small>0 {t("embedded LLM SDKs", "个内嵌 LLM SDK")}</small>
        </article>
        <article className="layer-card">
          <Layers3 aria-hidden="true" />
          <h3>{t("Architecture boundaries", "架构依赖边界")}</h3>
          <small>{t("AST-enforced dependencies", "AST 强制检查依赖")} · Layer 0–5</small>
          <div className="arch">
            <Diagram />
            <Diagram compact />
          </div>
        </article>
        <article>
          <GitCompareArrows />
          <h3>{t("Three independent judgments", "三个独立判断")}</h3>
          <strong className="judgments">
            Execution <span>≠</span> Evidence <span>≠</span> Claim
          </strong>
          <p>
            {t(
              "A successful run can omit a seed. A valid grid can reverse the expected ranking.",
              "跑通的实验可能漏掉一个种子，完整的证据也可能推翻预期排序。",
            )}
          </p>
        </article>
        <article className="kernel">
          <Database />
          <h3>{t("File-first state kernel", "文件优先的状态内核")}</h3>
          <p>
            {t(
              "Append to events.jsonl under a file lock. Rebuild snapshots from the ledger after an interrupted write.",
              "使用文件锁追加 events.jsonl，写入中断后从事件日志重建快照。",
            )}
          </p>
          <code>filelock → fsync → os.replace</code>
        </article>
      </div>
    </section>
  );
}
