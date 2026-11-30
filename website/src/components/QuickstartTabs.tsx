import { useState } from "react";
import { site } from "../data/site";
import { useText } from "../data/i18n";
import { Command, Panel, SectionHead, Tabs } from "./Controls";

function CommandStep({ n, label, command }: { n?: number; label: string; command: string }) {
  const t = useText();
  return (
    <div className="command-step">
      <small>
        {n && <b>{t(`Step ${n}`, `第 ${n} 步`)} · </b>}
        {label}
      </small>
      <Command command={command} />
    </div>
  );
}

export function QuickstartTabs() {
  const t = useText(),
    [mode, setMode] = useState(0);
  const names = [
    t("Offline demo", "离线演练"),
    t("Codex rehearsal", "Codex 演练"),
    t("OpenReview forum", "OpenReview 论坛"),
  ];
  return (
    <section className="band" id="quickstart">
      <div className="wrap">
        <SectionHead title={t("Quickstart", "快速开始")} />
        <Tabs
          id="modes"
          selected={mode}
          onSelect={setMode}
          label={t("Run mode", "运行模式")}
          options={names}
          className="underline"
        />
        <Panel id="modes" selected={mode} className="quick-content">
          {mode === 0 ? (
            <>
              <h3>{t("15-second offline demo", "15 秒离线演练")}</h3>
              <p>
                {t(
                  "From the repository root, use Python 3.11+, Git, and a POSIX shell. Install once in a virtual environment; replay without an API key, GPU, TeX, or OpenReview account.",
                  "在仓库根目录使用 Python 3.11+、Git 与 POSIX shell。先在虚拟环境中安装；演练无需 API key、GPU、TeX 或 OpenReview 账号。",
                )}
              </p>
              <CommandStep
                n={1}
                label={t("Install the harness", "安装框架")}
                command="python -m pip install -e ."
              />
              <CommandStep
                n={2}
                label={t("Run the offline fixture", "运行离线演练")}
                command={site.offline}
              />
            </>
          ) : mode === 1 ? (
            <>
              <h3>{t("Rehearse with the Codex CLI", "通过 Codex CLI 演练")}</h3>
              <p>
                {t(
                  "After installing the package, sign in with codex login on macOS. In a personal terminal, the harness runs generated CPU experiments under sandbox-exec for 23 fictional questions. Uses subscription quota; the offline fixture scores are not inputs.",
                  "安装软件包后在 macOS 上通过 codex login 登录。在个人终端中，框架为 23 条虚构问题生成 CPU 实验，并在 sandbox-exec 中执行。会消耗订阅额度，不使用离线演练的分数作为输入。",
                )}
              </p>
              <CommandStep
                n={1}
                label={t("Start the rehearsal", "开始演练")}
                command={site.codex}
              />
            </>
          ) : (
            <>
              <h3>{t("An author-visible OpenReview forum", "作者可见的 OpenReview 论坛")}</h3>
              <p>
                {t(
                  "Use a personal macOS terminal, signed-in Codex CLI, and a new private directory outside Git. Replace the forum ID and actor. Sign in to OpenReview only at the terminal and confirm sharing only when venue rules permit it. Ends at a local dry-run.",
                  "请在 macOS 个人终端登录 Codex CLI，并在 Git 之外使用全新的私有目录。替换论坛 ID 和操作者。仅在终端登录 OpenReview，且只在会议规则允许时确认共享。最终仅本地预演。",
                )}
              </p>
              <CommandStep
                n={1}
                label={t("Install the OpenReview reader", "安装 OpenReview 读取组件")}
                command={"python -m pip install -e '.[openreview]'"}
              />
              <CommandStep
                n={2}
                label={t("Open the private rehearsal", "开始私有演练")}
                command={site.forum}
              />
              <h4>{t("Separate response-only workflow", "独立的仅回复工作流")}</h4>
              <p>
                {t(
                  "Alternatively, from an initialized paper project with reviews, start the workflow without a manuscript build. This is not a follow-up command for the private rehearsal.",
                  "也可在已初始化并接入评审的论文项目中启动无需构建论文的工作流。这不是私有演练的后续命令。",
                )}
              </p>
              <CommandStep
                label={t("Alternative · initialized project", "替代路径 · 已初始化项目")}
                command={site.response}
              />
            </>
          )}
        </Panel>
      </div>
    </section>
  );
}
