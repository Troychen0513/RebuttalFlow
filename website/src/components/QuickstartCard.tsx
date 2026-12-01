import { useState } from "react";
import { Terminal } from "lucide-react";
import { useText } from "../data/i18n";
import { site, auditCommand, source } from "../data/site";
import { Command, Tabs, Panel } from "./Controls";
export function QuickstartCard() {
  const t = useText(),
    [tab, set] = useState(0);
  const modes = [
    t("Offline demo", "离线演练"),
    t("Evidence audit", "证据审计"),
    t("Codex rehearsal", "Codex 演练"),
    t("Local Web Studio", "本机 Web Studio"),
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
                  "From the checkout, in a Python 3.11+ virtual environment. Runs offline after installation; nothing is posted.",
                  "从仓库根目录的 Python 3.11+ 虚拟环境启动。安装后离线运行，不会发帖。",
                ),
                t(
                  "Check the sample draft against published results locally. No model call or submission.",
                  "在本地用公开结果核验示意草稿，不调用模型，不会提交。",
                ),
                t(
                  "macOS, Git, sandbox-exec and a signed-in Codex CLI. Uses subscription quota.",
                  "需要 macOS、Git、sandbox-exec 和已登录的 Codex CLI，会消耗订阅额度。",
                ),
                t(
                  "Use the repository virtual environment. Build the Studio, then open http://127.0.0.1:8765/#local.",
                  "在项目虚拟环境中构建工作台，然后访问 http://127.0.0.1:8765/#local。",
                ),
              ][tab]
            }
          </p>
          <Command
            command={
              [
                ["python -m pip install -e .", site.offline].join("\n"),
                auditCommand,
                site.codex,
                [
                  "python -m pip install -e '.[openreview]'",
                  "npm --prefix website install",
                  "npm --prefix website run build",
                  "python website/bridge/server.py",
                ].join("\n"),
              ][tab]
            }
          />
        </Panel>
      </div>
      <a
        className="audit-link"
        href={source("docs/cli-guide.md#respond-to-an-author-visible-openreview-forum")}
      >
        {t("OpenReview author CLI guide", "OpenReview 作者 CLI 指南")}
      </a>
    </section>
  );
}
