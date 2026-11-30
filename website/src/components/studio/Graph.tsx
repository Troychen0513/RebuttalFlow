import {
  Background,
  BaseEdge,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  ReactFlowProvider,
  type NodeProps,
  type EdgeProps,
  type Node,
} from "@xyflow/react";
import {
  Cable,
  ListFilter,
  ShieldCheck,
  LockKeyhole,
  ChartNoAxesColumn,
  Repeat2,
  ListChecks,
  Fingerprint,
  Workflow,
  Maximize,
  Minus,
  Plus,
  Check,
  Pause,
} from "lucide-react";
import { useReactFlow } from "@xyflow/react";
import { useText } from "../../data/i18n";
import { nodes } from "../../data/engine";

export const icons = [
  Cable,
  ListFilter,
  ShieldCheck,
  LockKeyhole,
  ChartNoAxesColumn,
  Repeat2,
  ListChecks,
  Fingerprint,
];
type Tile = {
  index: number;
  selected: boolean;
  active: boolean;
  complete: boolean;
  blocked: boolean;
  paused: boolean;
  pick: (i: number) => void;
};
function TileBody({ index: i, selected, active, complete, blocked, paused, pick }: Tile) {
  const t = useText(),
    n = nodes[i],
    Icon = icons[i],
    state = blocked
      ? "blocked"
      : paused
        ? "paused"
        : active
          ? "running"
          : complete
            ? "complete"
            : "idle";
  return (
    <button
      type="button"
      className={"tile" + (i === 7 ? " isolated" : "")}
      data-state={state}
      onClick={() => pick(i)}
      aria-pressed={selected}
      aria-current={active ? "step" : undefined}
    >
      <span className="tile-top">
        <span className="node-icon">
          <Icon size={19} />
        </span>
        <code>{String(i + 1).padStart(2, "0")}</code>
        <span className="node-signal" aria-hidden="true">
          {blocked ? (
            t("Blocked", "拦截")
          ) : paused ? (
            <Pause size={11} />
          ) : state === "complete" ? (
            <Check size={12} />
          ) : (
            <i className="lamp" />
          )}
        </span>
      </span>
      <strong>{t(...n.title)}</strong>
      <code>{n.file}</code>
      <span className="sr">
        {blocked
          ? t("Blocked", "已拦截")
          : paused
            ? t("Awaiting approval", "等待审批")
            : active
              ? t("Current step", "当前步骤")
              : complete
                ? t("Completed", "已完成")
                : ""}
      </span>
    </button>
  );
}
function FlowTile({ data }: NodeProps<Node<Tile>>) {
  const i = data.index;
  return (
    <>
      <Handle
        type="target"
        position={i === 4 ? Position.Top : i > 4 ? Position.Right : Position.Left}
        isConnectable={false}
      />
      <TileBody {...data} />
      <Handle
        type="source"
        position={i === 3 ? Position.Bottom : i > 3 ? Position.Left : Position.Right}
        isConnectable={false}
      />
      {i === 5 && (
        <>
          <Handle type="source" id="review" position={Position.Top} style={{ left: "30%" }} />
          <Handle type="target" id="revision" position={Position.Top} style={{ left: "70%" }} />
        </>
      )}
    </>
  );
}
function ReturnEdge({
  sourceX: x,
  sourceY: y,
  targetX: u,
  targetY: v,
  markerEnd,
  style,
}: EdgeProps) {
  return (
    <BaseEdge
      path={`M${x} ${y} C${x} ${y - 40},${u} ${v - 40},${u} ${v}`}
      markerEnd={markerEnd}
      style={style}
    />
  );
}
const nodeTypes = { tile: FlowTile },
  edgeTypes = { return: ReturnEdge };
function Zoom() {
  const { zoomIn, zoomOut, fitView } = useReactFlow(),
    t = useText();
  return (
    <div className="zoom">
      {[
        [Plus, () => zoomIn(), t("Zoom in", "放大")],
        [Minus, () => zoomOut(), t("Zoom out", "缩小")],
        [Maximize, () => fitView({ padding: 0.14 }), t("Fit graph", "适应画布")],
      ].map((entry, n) => {
        const [Icon, fn, title] = entry as [typeof Plus, () => unknown, string];
        return (
          <button key={n} type="button" aria-label={title} title={title} onClick={fn}>
            <Icon size={14} />
          </button>
        );
      })}
    </div>
  );
}
type Props = {
  selected: number;
  active: number;
  done: boolean;
  blocked: boolean;
  loop: boolean;
  moving: boolean;
  paused: boolean;
  visited?: number[];
  pick: (i: number) => void;
};
export function Graph(p: Props) {
  const t = useText(),
    tiles = nodes.map((_, i) => ({
      index: i,
      selected: i === p.selected,
      active: i === p.active && !p.done,
      paused: i === p.active && p.paused,
      complete: p.visited ? p.visited.includes(i) : p.done || (p.active >= 0 && i < p.active),
      blocked: p.blocked && i === p.active,
      pick: p.pick,
    }));
  const flowNodes = tiles.map((data, i) => ({
    id: String(i),
    type: "tile",
    data,
    position: { x: (i < 4 ? i : 7 - i) * 214, y: i < 4 ? 0 : 183 },
    width: 172,
    height: 98,
    draggable: false,
    focusable: false,
  }));
  const edges = [
    ...Array.from({ length: 7 }, (_, i) => {
      const entering = !p.done && i + 1 === p.active && tiles[i].complete;
      const color = entering
        ? "#22d3ee"
        : tiles[i].complete && tiles[i + 1].complete
          ? "#10b981"
          : "rgba(255,255,255,0.16)";
      return {
        id: "e" + i,
        source: String(i),
        target: String(i + 1),
        type: "smoothstep",
        animated: p.moving && entering,
        style: { stroke: entering ? "url(#wire)" : color, strokeWidth: 2 },
        markerEnd: { type: MarkerType.ArrowClosed, color, width: 14, height: 14 },
      };
    }),
    {
      id: "loop",
      source: "5",
      target: "5",
      sourceHandle: "review",
      targetHandle: "revision",
      type: "return",
      animated: p.loop,
      style: { stroke: p.loop ? "#f59e0b" : "rgba(255,255,255,0.16)", strokeWidth: 2 },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: p.loop ? "#f59e0b" : "rgba(255,255,255,0.16)",
      },
    },
  ];
  return (
    <section className="canvas">
      <div className="panel-cap">
        <span>
          <Workflow size={15} />
          {t("Workflow canvas", "工作流画布")}
        </span>
        <code>08 {t("nodes", "节点")}</code>
      </div>
      <div className="desktop-flow">
        <ReactFlowProvider>
          <ReactFlow
            nodes={flowNodes}
            edges={edges}
            nodeTypes={nodeTypes}
            edgeTypes={edgeTypes}
            nodesConnectable={false}
            nodesDraggable={false}
            elementsSelectable={false}
            edgesFocusable={false}
            panOnDrag
            zoomOnScroll={false}
            fitView
            fitViewOptions={{ padding: 0.14 }}
            minZoom={0.35}
            maxZoom={2}
            colorMode="dark"
            proOptions={{ hideAttribution: false }}
          >
            <svg width="0" height="0">
              <defs>
                <linearGradient id="wire" gradientUnits="userSpaceOnUse" x1="0" x2="760">
                  <stop stopColor="#6366f1" />
                  <stop offset="1" stopColor="#22d3ee" />
                </linearGradient>
              </defs>
            </svg>
            <Background color="rgba(255,255,255,0.08)" gap={16} size={1} />
          </ReactFlow>
          <Zoom />
        </ReactFlowProvider>
      </div>
      <div className="mobile-flow" data-revising={p.loop || undefined}>
        {tiles.map((tile) => (
          <TileBody key={tile.index} {...tile} />
        ))}
      </div>
      <div className="canvas-legend">
        <span>● {t("Worker", "工作节点")}</span>
        <span>◆ {t("Human gate", "人工审批")}</span>
        <span>▤ {t("Isolated writer", "隔离发布")}</span>
      </div>
    </section>
  );
}
