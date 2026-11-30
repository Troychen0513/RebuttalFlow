import { useText } from "../data/i18n";
import { site, source } from "../data/site";
import { disclaimer } from "../data/trace";
import { Brand } from "./Header";

export function Footer({ casePage }: { casePage: boolean }) {
  const t = useText();
  return (
    <footer>
      <div className="wrap">
        <div className="footer-top">
          <Brand />
          <a href={site.repository}>GitHub</a>
          <a href={source("docs/README.md")}>{t("Documentation", "文档")}</a>
        </div>
        {!casePage && (
          <div className="footer-meta">
            <span>
              {t("Offline fixture", "离线演练数据")}: {disclaimer}.
            </span>
            <span>
              {t(
                "Local login stays out of logs and agent environments.",
                "本机登录凭证不进入日志或 Agent 环境。",
              )}
            </span>
          </div>
        )}
      </div>
    </footer>
  );
}
