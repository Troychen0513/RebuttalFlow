import { useText } from "../data/i18n";

export function Diagram({ compact = false }: { compact?: boolean }) {
  const t = useText();
  const w = compact ? 340 : 920,
    h = compact ? 514 : 403;
  const core = compact ? 211 : 650,
    pub = compact ? 225 : 704;
  const lane = 48;
  const ys = compact ? [6, 72, 138, 309, 375, 441] : [8, 75, 142, 209, 276, 343];
  const left = compact ? 16 : 3;
  const width = core - (left - 3);
  const right = left + width;
  const mid = left + width / 2;
  const arrow = compact ? "compact-arrow" : "wide-arrow";
  const edges = [
    `M${mid} ${ys[0] + lane}V${ys[1]}`,
    `M${mid} ${ys[3] + lane}V${ys[4]}`,
    `M${mid} ${ys[4] + lane}V${ys[5]}`,
    ...(compact
      ? [
          // A left-hand bus feeds all three peer services, not a chain of L3 imports.
          ...[0, 1, 2].map((n) => `M${left} ${ys[1] + 24}H4V${ys[2] + 24 + n * 51}H${left}`),
          ...[0, 1].map((n) => `M${right} ${ys[2] + 24 + n * 51}H222V${ys[3] + 24}H${right}`),
        ]
      : [
          ...[108, 325, 542].map((x) => `M${mid} 123V132H${x}V142`),
          ...[108, 325].map((x) => `M${x} 190V199H${mid}V209`),
        ]),
  ];
  const bypass = compact
    ? `M174 288v9h66v${ys[5] + 24 - 297}H${right}`
    : `M647 166h34v201H${right}`;
  const node = (
    x: number,
    y: number,
    width: number,
    label: string,
    note: string,
    special = false,
  ) => (
    <g key={label}>
      <rect
        x={x}
        y={y}
        width={width}
        height={lane}
        rx="5"
        fill={special ? "var(--accent-soft)" : "var(--bg-surface)"}
        stroke={special ? "#93c5fd" : "var(--border-strong)"}
      />
      <text x={x + width / 2} y={y + 20} textAnchor="middle">
        {label}
      </text>
      <text className="diagram-note" x={x + width / 2} y={y + 38} textAnchor="middle">
        {note}
      </text>
    </g>
  );
  return (
    <svg
      className={compact ? "arch-mobile" : "arch-wide"}
      viewBox={`0 0 ${w} ${h}`}
      role="img"
      aria-label={t(
        "Package layers zero to five. Only the CLI reaches the isolated publisher; workers do not write state.",
        "从第零层到第五层。仅 CLI 通向隔离发布器；Worker 不写状态。",
      )}
    >
      <defs>
        {["normal", "isolation"].map((kind) => (
          <marker
            key={kind}
            id={arrow + kind}
            viewBox="0 0 8 8"
            refX="8"
            refY="4"
            markerWidth="6"
            markerHeight="6"
            orient="auto"
          >
            <path
              d="M0 0L8 4L0 8Z"
              fill={kind === "normal" ? "var(--text-muted)" : "var(--status-block)"}
            />
          </marker>
        ))}
      </defs>
      <g fill="none" stroke="var(--text-muted)" strokeWidth="1.5">
        {edges.map((d) => (
          <path key={d} d={d} markerEnd={`url(#${arrow}normal)`} />
        ))}
        <path
          className="models-edge"
          d={bypass}
          strokeDasharray="4 4"
          markerEnd={`url(#${arrow}normal)`}
        />
      </g>
      <text className="edge-note" x={compact ? 246 : 690} y={ys[4] + 24}>
        {t("models only", "仅依赖 models")}
      </text>
      <path
        d={`M${core + 3} ${ys[0] + lane / 2}H${(w + pub) / 2}V${ys[2]}`}
        fill="none"
        stroke="var(--status-block)"
        strokeDasharray="5 4"
        markerEnd={`url(#${arrow}isolation)`}
      />
      {node(left, ys[0], width, "L5   cli/", t("Human / agent interface", "人类与 Agent 接口"))}
      {node(
        left,
        ys[1],
        width,
        "L4   orchestrator/",
        t("Schedule · pause · resume", "调度 · 暂停 · 恢复"),
        true,
      )}
      {["L3   outer_loop/", "L3   inner_loop/", "L3   adapters/"].map((s, n) =>
        node(
          compact ? left : 3 + (n * core) / 3,
          ys[2] + (compact ? n * 51 : 0),
          compact ? width : core / 3 - 6,
          s,
          [
            t("Review & response", "审稿与回复"),
            t("Experiment & evidence", "实验与证据"),
            t("External agent workers", "外部 Agent 进程"),
          ][n],
        ),
      )}
      {node(left, ys[3], width, "L2   controller/", t("Sole state writer", "唯一状态写入者"), true)}
      {node(
        left,
        ys[4],
        width,
        "L1   state/",
        t("events.jsonl + atomic snapshots", "events.jsonl + 原子快照"),
      )}
      {node(left, ys[5], width, "L0   models/", t("Schemas without I/O", "无 I/O 的 Schema"))}
      <rect
        x={pub}
        y={ys[2]}
        width={w - pub - 3}
        height={compact ? 98 : 92}
        rx="3"
        fill="var(--block-bg)"
        stroke="var(--status-block)"
        strokeDasharray="5 4"
      />
      <rect
        x={(w + pub) / 2 - 49}
        y={ys[2] + 12}
        width="98"
        height="24"
        rx="5"
        fill="var(--bg-surface)"
      />
      <text x={(w + pub) / 2} y={ys[2] + 30} textAnchor="middle" fill="var(--status-block)">
        publisher/
      </text>
      <text className="diagram-note" x={(w + pub) / 2} y={ys[2] + 55} textAnchor="middle">
        {t("Isolated writer", "独立发布进程")}
      </text>
      <text className="publisher-note" x={(w + pub) / 2} y={ys[2] + 76} textAnchor="middle">
        {t("cli/ only", "仅 cli/ 可达")}
        <tspan x={compact ? (w + pub) / 2 : undefined} dy={compact ? 14 : 0}>
          {compact ? "" : " · "}
          {t("no agent access", "Agent 隔离")}
        </tspan>
      </text>
    </svg>
  );
}
