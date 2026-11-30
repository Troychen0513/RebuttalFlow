import { useEffect, useState } from "react";
import { LanguageContext, useText, type Language } from "./data/i18n";
import { WorkflowStudio } from "./components/studio/WorkflowStudio";
import { AuditCase, AuditHighlight, counterexampleClaimIndex } from "./components/AuditCase";
import { BentoSection } from "./components/BentoSection";
import { QuickstartCard } from "./components/QuickstartCard";
import { Header } from "./components/Header";
import { Footer } from "./components/Footer";
import { Roadmap } from "./components/Roadmap";
import { GitBranch } from "lucide-react";
function Intro() {
  const t = useText();
  return (
    <div className="intro">
      <div>
        <div className="breadcrumb">
          <GitBranch size={14} /> RebuttalFlow <span>/</span> {t("Playground", "演练场")}
        </div>
        <h1>{t("Workflow Studio", "工作流 Studio")}</h1>
        <p>
          {t(
            "Trace a review from intake to a hash-bound reply, one human gate at a time.",
            "从审稿接入到哈希绑定的回复，逐步核对每个需要人工确认的环节。",
          )}
        </p>
      </div>
      <span className="studio-badge">
        <i /> {t("Interactive workspace", "交互工作区")}
      </span>
    </div>
  );
}
export function App() {
  const [lang, change] = useState<Language>("en"),
    [local, setLocal] = useState(false);
  const [auditClaim, selectAuditClaim] = useState(counterexampleClaimIndex);
  useEffect(() => {
    document.documentElement.lang = lang === "en" ? "en" : "zh-CN";
  }, [lang]);
  return (
    <LanguageContext.Provider value={lang}>
      <div id="top" />
      <Header {...{ lang, change, local }} />
      <main id="main" className="wrap">
        <Intro />
        <AuditHighlight onActivate={() => selectAuditClaim(counterexampleClaimIndex)} />
        <WorkflowStudio {...{ local, setLocal }} />
        <AuditCase selected={auditClaim} select={selectAuditClaim} />
        <BentoSection />
        <QuickstartCard />
        <Roadmap />
      </main>
      <Footer />
    </LanguageContext.Provider>
  );
}
