import { useText } from "../data/i18n";
import { SectionHead } from "./Controls";

function Diagram({ compact = false }: { compact?: boolean }) {
  const t = useText();
  const w = compact ? 340 : 920,
    h = compact ? 514 : 403;
  const core = compact ? 211 : 650,
    pub = compact ? 225 : 704;
  const lane = 48;
  const ys = compact ? [6, 72, 138, 309, 375, 441] : [8, 75, 142, 209, 276, 343];
  const mid = 3 + core / 2;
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
        rx="2"
        fill={special ? "#edf3ff" : "white"}
        stroke={special ? "#7799dc" : "#b9c6d4"}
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
      <g fill="none" stroke="#6f8aa8" strokeWidth="1.5">
        <path
          d={`M${mid} ${ys[0] + lane}V${ys[1]} M${mid} ${ys[1] + lane}V${ys[2]} M${mid} ${ys[3] + lane}V${ys[4]} M${mid} ${ys[4] + lane}V${ys[5]}`}
        />
        {!compact && <path d="M111 142v-10h432v10 M111 190v9h217v10 M328 190v9" />}
      </g>
      <path
        d={`M${core + 3} ${ys[0] + lane / 2}H${(w + pub) / 2}V${ys[2]}`}
        fill="none"
        stroke="#b91c1c"
        strokeDasharray="5 4"
      />
      {node(3, ys[0], core, "L5   cli/", t("Human / agent interface", "人类与 Agent 接口"))}
      {node(
        3,
        ys[1],
        core,
        "L4   orchestrator/",
        t("Schedule · pause · resume", "调度 · 暂停 · 恢复"),
        true,
      )}
      {["L3   outer_loop/", "L3   inner_loop/", "L3   adapters/"].map((s, n) =>
        node(
          compact ? 3 : 3 + (n * core) / 3,
          ys[2] + (compact ? n * 51 : 0),
          compact ? core : core / 3 - 6,
          s,
          [
            t("Review & response", "审稿与回复"),
            t("Experiment & evidence", "实验与证据"),
            t("External agent workers", "外部 Agent 进程"),
          ][n],
        ),
      )}
      {node(3, ys[3], core, "L2   controller/", t("Sole state writer", "唯一状态写入者"), true)}
      {node(
        3,
        ys[4],
        core,
        "L1   state/",
        t("events.jsonl + atomic snapshots", "events.jsonl + 原子快照"),
      )}
      {node(3, ys[5], core, "L0   models/", t("Schemas without I/O", "无 I/O 的 Schema"))}
      <rect
        x={pub}
        y={ys[2]}
        width={w - pub - 3}
        height={compact ? 78 : 92}
        rx="3"
        fill="#fff8f7"
        stroke="#b91c1c"
        strokeDasharray="5 4"
      />
      <text x={(w + pub) / 2} y={ys[2] + 30} textAnchor="middle" fill="#b91c1c">
        publisher/
      </text>
      <text className="diagram-note" x={(w + pub) / 2} y={ys[2] + 55} textAnchor="middle">
        {t("Isolated writer", "独立发布进程")}
      </text>
    </svg>
  );
}

export function ArchitectureSection() {
  const t = useText();
  return (
    <section className="band tinted" id="architecture">
      <div className="wrap">
        <SectionHead
          title={t("Architecture", "架构")}
          text={t(
            "Agents propose changes. The Python controller decides what becomes state.",
            "Agent 提议变更，由 Python Controller 裁决哪些变更可以写入状态。",
          )}
        />
        <div className="columns principles">
          <article>
            <h3>{t("Not a coding agent", "不是 Coding Agent")}</h3>
            <p>
              {t(
                "No embedded LLM SDK, chat loop, or model-owned state. Reasoning runs in an external process.",
                "不内嵌 LLM SDK、对话循环或由模型掌控的状态。推理在外部进程运行。",
              )}
            </p>
          </article>
          <article>
            <h3>{t("Not a prompt pack", "不是提示词集合")}</h3>
            <p>
              {t(
                "State machines, locks, budgets, and path guards enforce the contract even when a worker ignores its instructions.",
                "状态机、协议锁、预算和路径守卫强制执行契约，不依赖 Worker 自觉遵守指令。",
              )}
            </p>
          </article>
          <article>
            <h3>{t("External orchestration", "外部编排框架")}</h3>
            <p>
              {t(
                "Claude Code, Codex, Mock, and Manual share a dispatch contract. The design reserves 12 controlled MCP tools; they are not a shipped interface.",
                "Claude Code、Codex、Mock 和 Manual 共用派发契约。设计中预留了 12 个受控 MCP 工具，尚未交付。",
              )}
            </p>
          </article>
        </div>
        <figure className="arch">
          <figcaption>
            {t("Package boundaries", "包依赖边界")}
            <code>Layer 0–5</code>
          </figcaption>
          <Diagram />
          <Diagram compact />
          <p>
            {t(
              "The outer review-and-response loop shares tasks and evidence with the inner experiment loop through the controller. Adapters launch workers. Only the controller commits events.jsonl and atomic snapshots; the orchestrator cannot import the publisher.",
              "审稿回复外环和实验证据内环通过 Controller 交接任务和证据。适配器启动 Worker。只有 Controller 提交 events.jsonl 及原子快照；编排器不能导入发布器。",
            )}
          </p>
        </figure>
        <div
          className="judgments"
          role="table"
          aria-label={t("Three independent judgments", "三层独立判断")}
        >
          <div className="columns" role="row">
            {[
              [
                t("Execution validity", "执行有效性"),
                t(
                  "A process can exit 0 with a missing seed.",
                  "进程可以以 0 退出，却漏掉一个种子。",
                ),
              ],
              [
                t("Evidence validity", "证据有效性"),
                t(
                  "A complete paired grid can still reverse the expected ranking.",
                  "完整的配对数据也可能推翻预期排序。",
                ),
              ],
              [
                t("Claim support", "主张支持度"),
                t(
                  "An ordered-pair win does not support an unordered-pair claim.",
                  "有序对上的胜出不能证实无序对上的主张。",
                ),
              ],
            ].map(([a, b]) => (
              <div role="cell" key={a}>
                <h4>{a}</h4>
                <p>{b}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
