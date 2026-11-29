import { useText } from "../data/i18n";
import { site, source } from "../data/site";
import { disclaimer } from "../data/trace";
import { Brand } from "./Header";

export function Footer() {
  const t = useText();
  return (
    <footer>
      <div className="wrap">
        <div className="footer-top">
          <Brand />
          <a href={site.repository}>GitHub</a>
          <a href={source("docs/README.md")}>{t("Documentation", "文档")}</a>
        </div>
        <div className="footer-meta">
          <span>
            {t("Offline fixture", "离线演练数据")}: {disclaimer}.
          </span>
          <span>{t("License: not declared in this checkout.", "许可：本仓库尚未声明。")}</span>
        </div>
      </div>
    </footer>
  );
}
