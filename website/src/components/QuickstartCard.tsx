import { useState } from "react";
import { Terminal } from "lucide-react";
import { useText } from "../data/i18n";
import { site } from "../data/site";
import { Command, Tabs, Panel } from "./Controls";
export function QuickstartCard() {
  const t = useText(),
    [tab, set] = useState(0);
  const modes = [
    t("Offline demo", "离线演练"),
    t("Codex rehearsal", "Codex 演练"),
    t("Local Web Studio", "本机 Web Studio"),
    t("OpenReview CLI", "OpenReview CLI"),
  ];
  return (
    <section id="quickstart" className="lower">
      <div className="section-title">
        <Terminal />
        <h2>{t("Quickstart", "快速开始")}</h2>
      </div>
      <div className="quick-window">
        <div className="term-title">
          <i />
          <i />
          <i />
          <code>rebuttalflow / shell</code>
        </div>
        <Tabs
          id="modes"
          options={modes}
          selected={tab}
          onSelect={set}
          label={t("Quickstart mode", "快速开始模式")}
        />
        <Panel id="modes" selected={tab}>
          <p>
            {
              [
                t(
                  "From the checkout, in a Python 3.11+ virtual environment. No API key, GPU or TeX.",
                  "从仓库根目录的 Python 3.11+ 虚拟环境启动。无需 API key、GPU 或 TeX。",
                ),
                t(
                  "macOS, Git, sandbox-exec and a signed-in Codex CLI. Uses subscription quota.",
                  "需要 macOS、Git、sandbox-exec 和已登录的 Codex CLI，会消耗订阅额度。",
                ),
                t(
                  "Build once from the repository root, then open http://127.0.0.1:8765. Use the repository virtual environment.",
                  "从仓库根目录构建，然后访问 http://127.0.0.1:8765。请使用项目虚拟环境。",
                ),
                t(
                  "In a personal macOS terminal. Choose a new private workspace outside Git; confirm venue policy before sharing review text.",
                  "在 macOS 个人终端运行。在 Git 之外创建私有目录，确认会议规则允许后再共享评审原文。",
                ),
              ][tab]
            }
          </p>
          <Command
            command={
              [
                ["python -m pip install -e .", site.offline].join("\n"),
                site.codex,
                [
                  "python -m pip install -e '.[openreview]'",
                  "npm --prefix website install",
                  "npm --prefix website run build",
                  "python website/bridge/server.py",
                ].join("\n"),
                site.forum,
              ][tab]
            }
          />
        </Panel>
      </div>
    </section>
  );
}
