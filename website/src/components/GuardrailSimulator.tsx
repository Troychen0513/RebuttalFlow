import { useState } from "react";
import { FilePenLine, FolderLock, KeyRound, ShieldCheck } from "lucide-react";
import { guardrails } from "../data/guardrails";
import { useText } from "../data/i18n";
import { Panel, SectionHead, Tabs } from "./Controls";

export function GuardrailSimulator() {
  const t = useText(),
    [selected, setSelected] = useState(0),
    item = guardrails[selected];
  const icons = [FilePenLine, FolderLock, KeyRound];
  return (
    <section id="guardrails" className="band">
      <div className="wrap">
        <SectionHead
          title={t("Try to break the harness", "试着突破防护")}
          text={t(
            "Three fault-injection scenarios, replayed locally as a simulation. No files, credentials, or approvals are touched.",
            "在页面中模拟三种故障注入场景，不接触文件、凭证或真实审批。",
          )}
        />
        <Tabs
          id="faults"
          label={t("Guardrail scenarios", "防护场景")}
          selected={selected}
          onSelect={setSelected}
          className="faults"
          options={guardrails.map((s, n) => {
            const Icon = icons[n];
            return (
              <>
                <Icon />
                <span>
                  <code>{s.id}</code>
                  {t(...s.action)}
                </span>
              </>
            );
          })}
        />
        <Panel id="faults" selected={selected} className="fault-result">
          <div className="fault-heading">
            <ShieldCheck size={22} />
            <h3>{t(...item.result)}</h3>
            <span className={"badge " + (item.exit ? "blocked" : "good")}>exit {item.exit}</span>
          </div>
          <p>{t(...item.detail)}</p>
          <figure className="diagnostic">
            <figcaption>
              {t("Simulated diagnostic", "模拟诊断")} <code>{item.id}</code>
            </figcaption>
            <pre>
              <code>
                {JSON.stringify(
                  {
                    action: t(...item.trigger),
                    [item.exit ? "error" : "result"]: {
                      code: item.signal,
                      message: t(...item.message),
                    },
                    exit_code: item.exit,
                    outcome: item.outcome,
                  },
                  null,
                  2,
                )}
              </code>
            </pre>
          </figure>
        </Panel>
      </div>
    </section>
  );
}
