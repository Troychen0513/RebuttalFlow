import { createContext, useContext } from "react";

export type Language = "en" | "zh";
export const LanguageContext = createContext<Language>("en");
export type Pair = readonly [string, string];
export const useText = () => {
  const language = useContext(LanguageContext);
  return (en: string, zh: string) => (language === "en" ? en : zh);
};
export const auditSection = "evidence-audit";
export const sections = [
  ["playground", "Playground", "演练场"],
  ["guardrails", "Guardrails", "防护"],
  ["architecture", "Architecture", "架构"],
  ["quickstart", "Quickstart", "快速开始"],
  [auditSection, "Case study", "公开案例"],
] as const;
