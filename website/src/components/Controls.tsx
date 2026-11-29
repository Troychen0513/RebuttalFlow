import { useEffect, useRef, useState, type ReactNode } from "react";
import { Check, Copy, Terminal } from "lucide-react";
import { useText } from "../data/i18n";

type TabsProps = {
  id: string;
  label: string;
  options: ReactNode[];
  selected: number;
  onSelect: (index: number) => void;
  vertical?: boolean;
  className?: string;
};
export function Tabs({
  id,
  label,
  options,
  selected,
  onSelect,
  vertical,
  className = "",
}: TabsProps) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  return (
    <div
      role="tablist"
      aria-label={label}
      aria-orientation={vertical ? "vertical" : "horizontal"}
      className={"tabs " + className}
    >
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
            const keys = [
              vertical ? "ArrowUp" : "ArrowLeft",
              vertical ? "ArrowDown" : "ArrowRight",
              "Home",
              "End",
            ];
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
  className,
}: {
  id: string;
  selected: number;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      role="tabpanel"
      id={id + "-panel"}
      aria-labelledby={id + "-tab-" + selected}
      tabIndex={0}
      className={className}
    >
      {children}
    </div>
  );
}

export function Command({ command }: { command: string }) {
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
        ? t("Copy unavailable; select the command", "无法复制，请选中命令")
        : t("Copy command", "复制命令");
  return (
    <div className="command">
      <Terminal size={17} aria-hidden="true" />
      <code>{command}</code>
      <button
        type="button"
        title={label}
        aria-label={label}
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(command);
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
    </div>
  );
}

export function SectionHead({ title, text }: { title: string; text?: string }) {
  return (
    <div className="section-head">
      <h2>{title}</h2>
      {text && <p>{text}</p>}
    </div>
  );
}
