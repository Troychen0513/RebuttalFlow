import { useEffect, useState } from "react";
import { auditSection, LanguageContext, useText, type Language } from "./data/i18n";
import { WorkflowStudio } from "./components/studio/WorkflowStudio";
import { AuditCase } from "./components/AuditCase";
import { BentoSection } from "./components/BentoSection";
import { QuickstartCard } from "./components/QuickstartCard";
import { Header } from "./components/Header";
import { Footer } from "./components/Footer";
import { Roadmap } from "./components/Roadmap";
import { GitBranch, Terminal } from "lucide-react";

const auditHash = "#" + auditSection;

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
      <a className="studio-quickstart" href="#quickstart">
        <Terminal size={15} aria-hidden="true" />
        {t("Local quickstart", "本地快速开始")}
      </a>
    </div>
  );
}
export function App() {
  const [lang, change] = useState<Language>("en"),
    [local, setLocal] = useState(false);
  const [route, setRoute] = useState(() => ({
    hash: location.hash,
    studioVisited: location.hash !== auditHash,
  }));
  const casePage = route.hash === auditHash;
  useEffect(() => {
    function navigate() {
      const hash = location.hash;
      setRoute((current) => ({ hash, studioVisited: current.studioVisited || hash !== auditHash }));
    }
    window.addEventListener("hashchange", navigate);
    return () => window.removeEventListener("hashchange", navigate);
  }, []);
  useEffect(() => {
    if (casePage) {
      window.scrollTo(0, 0);
      if (route.studioVisited) document.getElementById("audit-heading")?.focus({ preventScroll: true });
    } else if (route.hash) {
      document.getElementById(route.hash.slice(1))?.scrollIntoView();
    }
  }, [casePage, route.hash, route.studioVisited]);
  useEffect(() => {
    document.documentElement.lang = lang === "en" ? "en" : "zh-CN";
    document.title = casePage
      ? "Noise2Same | RebuttalFlow"
      : lang === "en"
        ? "RebuttalFlow | Workflow Studio"
        : "RebuttalFlow | 工作流 Studio";
  }, [casePage, lang]);
  return (
    <LanguageContext.Provider value={lang}>
      <div id="top" />
      <Header {...{ lang, change, local, casePage }} />
      <main id="main" className="wrap" tabIndex={-1}>
        {casePage && <AuditCase />}
        {route.studioVisited && (
          <div hidden={casePage}>
            <Intro />
            <WorkflowStudio {...{ local, setLocal }} />
            <BentoSection />
            <QuickstartCard />
            <Roadmap />
          </div>
        )}
      </main>
      <Footer casePage={casePage} />
    </LanguageContext.Provider>
  );
}
