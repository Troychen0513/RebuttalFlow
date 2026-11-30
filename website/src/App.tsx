import { useEffect, useState } from "react";
import { LanguageContext, type Language } from "./data/i18n";
import { Header } from "./components/Header";
import { Hero } from "./components/Hero";
import { TraceInspector } from "./components/TraceInspector";
import { GuardrailSimulator } from "./components/GuardrailSimulator";
import { ArchitectureSection } from "./components/ArchitectureSection";
import { QuickstartTabs } from "./components/QuickstartTabs";
import { Roadmap } from "./components/Roadmap";
import { Footer } from "./components/Footer";

export function App() {
  const [lang, setLang] = useState<Language>("en");
  const [question, setQuestion] = useState(0);
  const [stage, setStage] = useState(0);
  useEffect(() => {
    document.documentElement.lang = lang === "zh" ? "zh-CN" : "en";
  }, [lang]);
  return (
    <LanguageContext.Provider value={lang}>
      <Header lang={lang} change={setLang} />
      <main id="main">
        <Hero
          inspectEvidence={() => {
            setQuestion(0);
            setStage(2);
          }}
        />
        <TraceInspector {...{ question, setQuestion, stage, setStage }} />
        <GuardrailSimulator />
        <ArchitectureSection />
        <QuickstartTabs />
        <Roadmap />
      </main>
      <Footer />
    </LanguageContext.Provider>
  );
}
