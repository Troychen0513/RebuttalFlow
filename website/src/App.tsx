import { useEffect, useState } from "react";
import { auditSection, LanguageContext, useText, type Language } from "./data/i18n";
import { WorkflowStudio } from "./components/studio/WorkflowStudio";
import { AuditCase } from "./components/AuditCase";
import { ProjectPage } from "./components/project/ProjectPage";
import { Header } from "./components/Header";
import { Footer } from "./components/Footer";
import { ScanLine, Terminal } from "lucide-react";
import { ReviewSketch } from "./components/FigureIcon";

const auditHash = "#" + auditSection;
const isStudio = (hash: string) =>
  ["#studio", "#playground", "#local", "#guardrails"].includes(hash);

function Intro() {
  const t = useText();
  return (
    <div className="intro">
      <ReviewSketch />
      <div className="intro-title">
        <h1>{t("RebuttalFlow Studio", "RebuttalFlow 工作台")}</h1>
        <p>
          {t(
            "From reviewer comments to evidence-backed replies.",
            "从审稿意见，到有证据支撑的回复。",
          )}
        </p>
      </div>
      <div className="intro-links">
        <a className="studio-quickstart" href="#architecture">
          <ScanLine size={15} />
          {t("Framework figure", "框架图")}
        </a>
        <a className="studio-quickstart" href="#quickstart">
          <Terminal size={15} />
          {t("Local quickstart", "本地快速开始")}
        </a>
      </div>
    </div>
  );
}
export function App() {
  const [lang, change] = useState<Language>("en"),
    [local, setLocal] = useState(false);
  const [route, setRoute] = useState(() => ({
    hash: location.hash,
    studioVisited: isStudio(location.hash),
  }));
  const casePage = route.hash === auditHash;
  const studio = isStudio(route.hash);
  useEffect(() => {
    function navigate() {
      const hash = location.hash;
      setRoute((current) => ({ hash, studioVisited: current.studioVisited || isStudio(hash) }));
    }
    window.addEventListener("hashchange", navigate);
    return () => window.removeEventListener("hashchange", navigate);
  }, []);
  useEffect(() => {
    if (casePage) {
      window.scrollTo(0, 0);
      if (route.studioVisited)
        document.getElementById("audit-heading")?.focus({ preventScroll: true });
    } else if (studio && route.hash !== "#guardrails") {
      window.scrollTo(0, 0);
      document.getElementById("studio")?.focus({ preventScroll: true });
    } else if (route.hash) {
      document.getElementById(route.hash.slice(1))?.scrollIntoView();
    }
  }, [casePage, studio, route.hash, route.studioVisited]);
  useEffect(() => {
    document.documentElement.lang = lang === "en" ? "en" : "zh-CN";
    document.title = casePage
      ? "Noise2Same | RebuttalFlow"
      : studio
        ? lang === "en"
          ? "RebuttalFlow | Workflow Studio"
          : "RebuttalFlow | 工作台"
        : "RebuttalFlow";
  }, [casePage, studio, lang]);
  return (
    <LanguageContext.Provider value={lang}>
      <div id="top" />
      <Header {...{ lang, change, local, casePage, studio }} hash={route.hash} />
      <main id="main" className="wrap" tabIndex={-1}>
        {casePage && <AuditCase />}
        {!casePage && !studio && <ProjectPage />}
        {route.studioVisited && (
          <div id="studio" tabIndex={-1} hidden={!studio}>
            <Intro />
            <WorkflowStudio {...{ local, setLocal }} visible={studio} />
          </div>
        )}
      </main>
      <Footer casePage={casePage} />
    </LanguageContext.Provider>
  );
}
