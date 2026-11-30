const sprite = new URL("../assets/workflow-symbols.svg", import.meta.url).href;

export type SymbolName =
  | "review"
  | "triage"
  | "confirm"
  | "clarify"
  | "edit"
  | "test"
  | "protocol"
  | "evidence"
  | "critic"
  | "audit"
  | "publisher"
  | "controller"
  | "agent"
  | "ledger";

export function FigureIcon({ name }: { name: SymbolName }) {
  return (
    <svg className="figure-icon" aria-hidden="true" focusable="false">
      <use href={sprite + "#" + name} width="100%" height="100%" />
    </svg>
  );
}

export function ReviewSketch() {
  return (
    <svg className="review-sketch" viewBox="0 0 120 84" aria-hidden="true">
      <g
        fill="none"
        stroke="#697970"
        strokeWidth="1.8"
        strokeLinejoin="round"
        strokeLinecap="round"
      >
        <path d="M42 42H65 M65 42V16 Q65 12 69 12H83 M65 42H83 M65 42V68 Q65 72 69 72H83" />
        {[12, 42, 72].map((y) => (
          <path key={y} d={`M79 ${y - 3}l5 3-5 3`} />
        ))}
      </g>
      <use href={sprite + "#review"} x="0" y="22" width="49" height="40" />
      {(["clarify", "edit", "test"] as const).map((name, i) => (
        <use key={name} href={sprite + "#" + name} x="89" y={i * 30} width="29" height="24" />
      ))}
    </svg>
  );
}
