import { Github, Menu, X } from "lucide-react";
import { useState } from "react";
import { auditSection, sections, useText, type Language } from "../data/i18n";
import { site } from "../data/site";

export function Brand() {
  return (
    <a className="brand" href="#top">
      <img src={import.meta.env.BASE_URL + "mark.svg"} width="29" height="29" alt="" />
      {site.name}
    </a>
  );
}
export function Header({
  lang,
  change,
  local,
  casePage,
}: {
  lang: Language;
  change: (lang: Language) => void;
  local: boolean;
  casePage: boolean;
}) {
  const t = useText(),
    [menu, setMenu] = useState(false);
  return (
    <header>
      <a className="skip" href={casePage ? "#" + auditSection : "#main"}>
        {t("Skip to content", "跳至正文")}
      </a>
      <div className="wrap header-inner">
        <div className="wordmark">
          <Brand />
          <code>v0.1</code>
        </div>
        <nav
          id="navigation"
          aria-label={t("Main navigation", "主导航")}
          className={menu ? "open" : ""}
        >
          {sections.map(([id, en, zh]) => (
            <a
              key={id}
              onClick={() => setMenu(false)}
              href={"#" + id}
              aria-current={casePage && id === auditSection ? "page" : undefined}
            >
              {t(en, zh)}
            </a>
          ))}
        </nav>
        <div className="head-actions">
          {!casePage && (
            <span className="connection">
              <i />
              {local ? t("Local Live", "本地实跑") : t("Sandbox", "沙盒")}
            </span>
          )}
          <div className="lang" role="group" aria-label={t("Language", "语言")}>
            <button lang="en" aria-pressed={lang === "en"} onClick={() => change("en")}>
              EN
            </button>
            <span>/</span>
            <button lang="zh-CN" aria-pressed={lang === "zh"} onClick={() => change("zh")}>
              中文
            </button>
          </div>
          <a className="repo" href={site.repository} aria-label="GitHub">
            <Github size={17} />
            <span>GitHub</span>
          </a>
          <button
            className="menu"
            aria-label={t("Navigation menu", "导航菜单")}
            aria-expanded={menu}
            aria-controls="navigation"
            onClick={() => setMenu(!menu)}
          >
            {menu ? <X /> : <Menu />}
          </button>
        </div>
      </div>
    </header>
  );
}
