import { createContext, useContext } from "react";

export type Language = "en" | "zh";
export const LanguageContext = createContext<Language>("en");
export type Pair = readonly [string, string];
export const heroDeck: Pair = [
  "External research workflow orchestration for coding agents.",
  "面向 Coding Agent 的外部科研工作流编排框架。",
];
export const useText = () => {
  const language = useContext(LanguageContext);
  return (en: string, zh: string) => (language === "en" ? en : zh);
};
export const sections = [
  ["trace", "Trace", "轨迹"],
  ["guardrails", "Guardrails", "防护"],
  ["architecture", "Architecture", "架构"],
  ["quickstart", "Quickstart", "快速开始"],
  ["roadmap", "Roadmap", "路线图"],
] as const;
export const steps: Pair[] = [
  ["Review intake", "审稿接入"],
  ["Protocol lock", "协议锁定"],
  ["Run & evidence", "运行与证据"],
  ["Author & Critic", "撰写与审校"],
  ["Deterministic audit", "确定性审计"],
  ["Approval & dry-run", "审批与预演"],
];
