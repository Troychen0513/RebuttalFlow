import {
  Background,
  BaseEdge,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  useStore,
  type NodeProps,
  type EdgeProps,
  type Node,
} from "@xyflow/react";
import {
  Hand,
  ScanLine,
  RotateCw,
  Workflow,
  Maximize,
  Minus,
  Plus,
  Check,
  Pause,
} from "lucide-react";
import { useEffect } from "react";
import { useText } from "../../data/i18n";
import { nodes } from "../../data/engine";
import { FigureIcon } from "../FigureIcon";

const symbols = [
  "review",
  "triage",
  "confirm",
  "protocol",
  "evidence",
  "critic",
  "audit",
  "publisher",
] as const;
const captions = [
  ["Quote + source ID", "引文与来源 ID"],
  ["Split & cluster", "拆分并聚类"],
  ["Human gate 01", "人工审批 01"],
  ["Spec + hash", "协议与哈希"],
  ["Runs + evidence IDs", "运行记录与证据 ID"],
  ["Draft · revise · accept", "起草 · 修订 · 接受"],
  ["Coverage + citations", "覆盖与引用"],
  ["Gate 02 · dry-run", "审批 02 · 发布预演"],
] as const;
const stages = [
  { title: ["Review & route", "审稿与分流"], kind: "review", indices: [0, 1, 2] },
  { title: ["Test & validate", "实验与验证"], kind: "evidence", indices: [3, 4] },
  { title: ["Draft & audit", "撰写与审计"], kind: "reply", indices: [5, 6, 7] },
] as const;
export function NodeIcon({ index }: { index: number }) {
  return <FigureIcon name={symbols[index]} />;
}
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
      <NodeIcon index={i} />
      <span className="tile-copy">
        <span className="tile-top">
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
        <strong>{i === 6 ? t("Reply audit", "回复审计") : t(...n.title)}</strong>
        <small>{t(captions[i][0], captions[i][1])}</small>
      </span>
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
        position={i === 3 || i === 5 ? Position.Left : i === 4 ? Position.Bottom : Position.Top}
        isConnectable={false}
      />
      <TileBody {...data} />
      <Handle
        type="source"
        position={i === 2 || i === 4 ? Position.Right : i === 3 ? Position.Top : Position.Bottom}
        isConnectable={false}
      />
      {i === 5 && (
        <>
          <Handle type="source" id="review" position={Position.Right} style={{ top: "30%" }} />
          <Handle type="target" id="revision" position={Position.Right} style={{ top: "70%" }} />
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
      path={`M${x} ${y} C${x + 30} ${y},${u + 30} ${v},${u} ${v}`}
      markerEnd={markerEnd}
      style={style}
    />
  );
}
function StageHeading({ index }: { index: number }) {
  const t = useText();
  const [en, zh] = stages[index].title;
  return (
    <span className="phase-heading">
      <b>{String.fromCharCode(65 + index)}</b>
      {t(en, zh)}
    </span>
  );
}
function PhaseFrame({ data }: NodeProps<Node<{ index: number }>>) {
  return (
    <div className="phase-frame" data-phase={stages[data.index].kind}>
      <StageHeading index={data.index} />
    </div>
  );
}
const nodeTypes = { tile: FlowTile, phase: PhaseFrame },
  edgeTypes = { return: ReturnEdge };
const framing = { padding: 0.09, maxZoom: 1.4 };
function Zoom() {
  const { zoomIn, zoomOut, fitView } = useReactFlow(),
    t = useText();
  const width = useStore((s) => s.width);
  const height = useStore((s) => s.height);
  useEffect(() => {
    if (width && height) void fitView(framing);
  }, [width, height, fitView]);
  return (
    <div className="zoom">
      {[
        [Plus, () => zoomIn(), t("Zoom in", "放大")],
        [Minus, () => zoomOut(), t("Zoom out", "缩小")],
        [Maximize, () => fitView(framing), t("Fit graph", "适应画布")],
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
  const positions = [
    [0, 0],
    [0, 1],
    [0, 2],
    [1, 2],
    [1, 0],
    [2, 0],
    [2, 1],
    [2, 2],
  ];
  const flowNodes: Node[] = [
    ...stages.map((_, i) => ({
      id: "phase-" + i,
      type: "phase",
      data: { index: i },
      position: { x: i * 253 - 15, y: -44 },
      width: i === 2 ? 238 : 218,
      height: 326,
      focusable: false,
      selectable: false,
      draggable: false,
    })),
    ...tiles.map((data, i) => ({
      id: String(i),
      type: "tile",
      data,
      position: { x: positions[i][0] * 253, y: positions[i][1] * 101 },
      width: 188,
      height: 68,
      zIndex: 2,
      draggable: false,
      focusable: false,
    })),
  ];
  const edges = [
    ...Array.from({ length: 7 }, (_, i) => {
      const entering = !p.done && i + 1 === p.active && tiles[i].complete;
      const color = entering
        ? "#286457"
        : tiles[i].complete && tiles[i + 1].complete
          ? "#32836d"
          : "#687b76";
      return {
        id: "e" + i,
        source: String(i),
        target: String(i + 1),
        type: "smoothstep",
        zIndex: 1,
        ...(i === 3
          ? {
              label: t("Seeds · metric · budget", "种子 · 指标 · 预算"),
              labelStyle: { fill: "#345c4c", fontSize: 12 },
              labelBgStyle: { fill: "#e7f4eb" },
            }
          : {}),
        animated: p.moving && entering,
        style: { stroke: color, strokeWidth: 2 },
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
      zIndex: 1,
      animated: p.loop,
      style: { stroke: p.loop ? "#98651b" : "#806c91", strokeWidth: 2 },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: p.loop ? "#98651b" : "#806c91",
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
            fitViewOptions={framing}
            minZoom={0.35}
            maxZoom={2}
            colorMode="light"
            proOptions={{ hideAttribution: false }}
          >
            <Background color="#cdd6ce" gap={16} size={1} />
          </ReactFlow>
          <Zoom />
        </ReactFlowProvider>
      </div>
      <div className="mobile-flow" data-revising={p.loop || undefined}>
        {stages.map((stage, i) => (
          <div key={stage.kind} className="mobile-stage" data-phase={stage.kind}>
            <StageHeading index={i} />
            {stage.indices.map((n) => (
              <TileBody key={n} {...tiles[n]} />
            ))}
          </div>
        ))}
      </div>
      <div className="canvas-legend">
        <span>
          <Hand />
          {t("Human gate", "人工审批")}
        </span>
        <span>
          <RotateCw />
          {t("Revision loop", "修订回路")}
        </span>
        <span>
          <ScanLine />
          {t("Isolated publisher", "隔离发布")}
        </span>
      </div>
    </section>
  );
}
