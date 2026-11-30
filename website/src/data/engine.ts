import { issues } from "./trace";
import type { Pair } from "./i18n";

export const nodes: { title: Pair; file: string; tone: string }[] = [
  { title: ["OpenReview Sync", "OpenReview 同步"], file: "forum.json", tone: "blue" },
  { title: ["Agent: Triage", "Agent：问题分流"], file: "issue triage", tone: "violet" },
  { title: ["Confirm Triage", "确认分流"], file: "HITL gate 01", tone: "amber" },
  { title: ["Protocol Lock", "协议锁定"], file: "task_spec.yaml", tone: "cyan" },
  { title: ["Runner & Evidence", "执行与证据"], file: "metrics.json", tone: "green" },
  { title: ["Author ↔ Critic", "撰写 ↔ 审校"], file: "critiques.json", tone: "violet" },
  { title: ["Deterministic Audit", "确定性审计"], file: "audit_report.json", tone: "cyan" },
  { title: ["Isolated Publisher", "隔离发布器"], file: "HITL gate 02", tone: "red" },
];
export const phaseNode = {
  idle: 0,
  sync: 0,
  triage: 1,
  gate1: 2,
  lock: 3,
  evidence: 4,
  author_v1: 5,
  revise: 5,
  author_v2: 5,
  accept: 5,
  audit: 6,
  gate2: 7,
  tampered: 7,
  blocked: 3,
  done: 7,
} as const;
export type Phase = keyof typeof phaseNode;
export type Fault = "none" | "FI-07" | "FI-09" | "FI-10";
export type Log = {
  timestamp: string;
  actor: string;
  entity_id: string;
  old_state?: string | null;
  new_state: string;
  payload?: unknown;
};
export type State = { phase: Phase; logs: Log[]; replayed: number; alteredHash?: string };
export const initial: State = { phase: "idle", logs: [], replayed: 0 };
const auto: Partial<Record<Phase, Phase>> = {
  sync: "triage",
  triage: "gate1",
  lock: "evidence",
  evidence: "author_v1",
  author_v1: "revise",
  revise: "author_v2",
  author_v2: "accept",
  accept: "audit",
  audit: "gate2",
};
export const automatic = (p: Phase) => auto[p] !== undefined;
type Action = {
  type: "start" | "tick" | "confirm" | "tamper" | "approve" | "reset";
  time: string;
  fault?: Fault;
  hash?: string;
};
export function advance(s: State, a: Action): State {
  if (a.type === "reset") return initial;
  const p = s.phase,
    i = issues[0];
  let phase: Phase | undefined,
    payload: unknown,
    actor = "controller",
    replayed = s.replayed;
  if (a.type === "start" && p === "idle") phase = "sync";
  if (a.type === "tick") {
    phase = auto[p];
    if (p === "lock" && a.fault === "FI-07") {
      phase = "blocked";
      payload = { dispatch: "rejected_by_guard", task_state: "needs_human_review" };
    }
    if (p === "sync" && a.fault === "FI-10")
      payload = { guard: "env_scrubbed", worker_stdout: {}, credentials_exposed: 0 };
    if (phase === "evidence") payload = { metrics_sha256: i.run.metrics_sha256 };
    if (p === "evidence" && replayed < 10) {
      phase = "evidence";
      replayed++;
      payload = { fixture_archives_replayed: replayed, total: 10 };
    }
    if (phase === "revise" || phase === "accept") {
      actor = "agent:critic";
      payload = { verdict: phase };
    }
  }
  if (a.type === "confirm" && p === "gate1") {
    phase = "lock";
    actor = "human:visitor";
    payload = { protocol_hash: i.run.protocol_hash };
  }
  if ((p === "gate2" || p === "tampered") && a.hash) {
    actor = "human:visitor";
    if (a.type === "tamper" && a.hash !== i.dry.content_hash) {
      phase = "tampered";
      payload = {
        issue_state: "drafted",
        error: "content_hash_mismatch",
        expected: i.dry.content_hash,
        actual: a.hash,
        published: 0,
      };
    }
    if (a.type === "approve" && a.hash === i.dry.content_hash) {
      phase = "done";
      payload = { content_hash: a.hash, dry_run: true, used: false, published: 0 };
    }
  }
  if (!phase) return s;
  return {
    phase,
    replayed,
    alteredHash: phase === "tampered" ? a.hash : undefined,
    logs: [
      ...s.logs,
      {
        timestamp: a.time,
        actor,
        entity_id: nodes[phaseNode[phase]].file,
        old_state: p,
        new_state: phase,
        payload,
      },
    ],
  };
}
export async function digest(text: string) {
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return (
    "sha256:" + Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, "0")).join("")
  );
}
