import { useEffect, useRef, useState, type ReactNode } from "react";
import { Check, Copy, Terminal } from "lucide-react";
import { useText } from "../data/i18n";

type TabsProps = {
  id: string;
  label: string;
  options: ReactNode[];
  selected: number;
  onSelect: (index: number) => void;
};
export function Tabs({ id, label, options, selected, onSelect }: TabsProps) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  return (
    <div role="tablist" aria-label={label} className="tabs">
      {options.map((option, i) => (
        <button
          key={i}
          type="button"
          role="tab"
          ref={(el) => {
            refs.current[i] = el;
          }}
          id={id + "-tab-" + i}
          aria-controls={id + "-panel"}
          aria-selected={selected === i}
          tabIndex={selected === i ? 0 : -1}
          onClick={() => onSelect(i)}
          onKeyDown={(event) => {
            const keys = ["ArrowLeft", "ArrowRight", "Home", "End"];
            const k = keys.indexOf(event.key);
            if (k < 0) return;
            event.preventDefault();
            const n = options.length;
            const next = [(i + n - 1) % n, (i + 1) % n, 0, n - 1][k];
            onSelect(next);
            refs.current[next]?.focus();
          }}
        >
          {option}
        </button>
      ))}
    </div>
  );
}

export function Panel({
  id,
  selected,
  children,
}: {
  id: string;
  selected: number;
  children: ReactNode;
}) {
  return (
    <div role="tabpanel" id={id + "-panel"} aria-labelledby={id + "-tab-" + selected} tabIndex={0}>
      {children}
    </div>
  );
}

export function CopyButton({ text, name }: { text: string; name: string }) {
  const t = useText();
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  useEffect(() => {
    if (state === "idle") return;
    const timer = window.setTimeout(() => setState("idle"), 2200);
    return () => window.clearTimeout(timer);
  }, [state]);
  const label =
    state === "copied"
      ? t("Copied", "已复制")
      : state === "failed"
        ? t("Copy unavailable; select the text", "无法复制，请选中文字")
        : name;
  return (
    <>
      <button
        type="button"
        title={label}
        aria-label={label}
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(text);
            setState("copied");
          } catch {
            setState("failed");
          }
        }}
      >
        {state === "copied" ? <Check size={16} /> : <Copy size={16} />}
      </button>
      <span role="status" className={state === "idle" ? "sr" : "copy-feedback"}>
        {state !== "idle" && label}
      </span>
    </>
  );
}

export function Command({ command }: { command: string }) {
  const t = useText();
  return (
    <div className="command">
      <Terminal size={17} aria-hidden="true" />
      <code>
        {command.split(/(\s+)/).map((token, i) =>
          /^(?:python|rebuttal|npm)$/.test(token) || /^-{1,2}[a-z]/.test(token) ? (
            <span className={token.startsWith("-") ? "cli-flag" : "cli-bin"} key={i}>
              {token}
            </span>
          ) : (
            token
          ),
        )}
      </code>
      <CopyButton text={command} name={t("Copy command", "复制命令")} />
    </div>
  );
}
