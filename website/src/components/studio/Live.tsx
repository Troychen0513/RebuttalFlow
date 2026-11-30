import { useState, useEffect, useRef } from "react";
import { ShieldCheck } from "lucide-react";
import { useText, type Pair } from "../../data/i18n";
import type { Log } from "../../data/engine";
import { nodes } from "../../data/engine";

export const localOrigin = "http://127.0.0.1:8765";
export type View = {
  next: string;
  node: number;
  revision: string;
  material: Record<string, unknown>;
  workspace: string;
  agent: "Codex" | "Claude Code";
};
const actions: Record<string, Pair> = {
  triage: ["Authorize triage", "授权分流"],
  confirm_issues: ["Confirm reviewed issues", "确认已核对的问题"],
  plan_and_run: ["Draft design-only replies", "起草仅含设计的回复"],
  review_drafts: ["Request independent critique", "请求独立审校"],
  audit: ["Audit & preview", "审计与预览"],
  confirm_routes: ["Confirm exact audience and route", "确认确切受众与路由"],
  approve_dry_run: ["Sign Approval & Dry-Run", "签发审批并预演"],
};
async function post(path: string, body: unknown) {
  if (location.origin !== localOrigin) throw Error("Open the loopback Studio.");
  const r = await fetch("/api/sessions" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
    credentials: "omit",
    redirect: "error",
  });
  const v = await r.json();
  if (!r.ok) throw Error(v.error || "Bridge request declined.");
  return v;
}
export function useLocal() {
  const [view, setView] = useState<View | null>(null),
    [id, setId] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [logs, setLogs] = useState<Log[]>([]);
  const locked = useRef(false);
  const [history, setHistory] = useState<Record<number, View>>({});
  useEffect(() => {
    if (!id) return;
    const stream = new EventSource("/api/sessions/" + id + "/events");
    stream.onmessage = (e) => setLogs((old) => [...old.slice(-199), JSON.parse(e.data)]);
    return () => stream.close();
  }, [id]);
  async function execute(fn: () => Promise<View>) {
    if (locked.current) return;
    locked.current = true;
    setBusy(true);
    setError("");
    try {
      const v = await fn();
      setView(v);
      setHistory((old) => ({ ...old, [v.node]: v }));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Local action stopped.");
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }
  return {
    view,
    busy,
    error,
    logs,
    history,
    reset() {
      if (!locked.current) {
        setId("");
        setView(null);
        setLogs([]);
        setError("");
        setHistory({});
      }
    },
    start(forum_url: string, email: string, password: string) {
      return execute(async () => {
        const sess = await post("", { forum_url });
        setId(sess.session_id);
        setView(sess);
        const request = post("/" + sess.session_id + "/sync", { forum_url, email, password });
        email = password = "";
        const synced = await request;
        setHistory({ 0: { ...synced, node: 0 } });
        return synced;
      });
    },
    step(issues: string[]) {
      return execute(() =>
        post("/" + id + "/step", {
          action: view?.next,
          revision: view?.revision,
          confirm: true,
          issues,
        }),
      );
    },
  };
}
export function LocalInspector({
  live,
  selected,
}: {
  live: ReturnType<typeof useLocal>;
  selected: number;
}) {
  const t = useText(),
    current = live.view?.node === selected,
    v = current ? live.view : live.history[selected],
    [consent, setConsent] = useState(false),
    [checked, check] = useState<string[]>([]);
  const records = (v?.material.issues || []) as { id: string; quote: string; strategy: string }[];
  useEffect(() => {
    setConsent(false);
    check([]);
  }, [v?.revision]);
  return (
    <aside className="inspector">
      <div className="panel-cap">
        <span>
          <ShieldCheck size={15} />
          {t("Local session inspector", "本地会话检查器")}
        </span>
      </div>
      <div className="inspect-scroll">
        <h3>{t(...nodes[selected].title)}</h3>
        <p>
          {t(
            "Read-only forum sync. Real reviews use the design-only author workflow, not the sandbox experiments.",
            "只读同步论坛。真实评审走仅生成设计的作者工作流，不执行演练实验。",
          )}
        </p>
        {v && (
          <>
            <code>{v.next}</code>
            <pre>{JSON.stringify(v.material, null, 2)}</pre>
            <small className="hash">{v.workspace}</small>
          </>
        )}
        {v?.next === "triage" && (
          <p className="warn">
            {t(
              `Only authorize sharing the exact fields above with ${v.agent} if venue rules permit it. Model calls use your account's quota or incur API charges.`,
              `仅在会议规则允许时将上述确切字段交给 ${v.agent}。调用会消耗账户额度或产生 API 费用。`,
            )}
          </p>
        )}
        {current && v && actions[v.next] && (
          <>
            {records.map((r) => (
              <label className="checkrow" key={r.id}>
                <input
                  type="checkbox"
                  checked={checked.includes(r.id)}
                  onChange={(e) =>
                    check(e.target.checked ? [...checked, r.id] : checked.filter((x) => x !== r.id))
                  }
                />
                {r.id}
              </label>
            ))}
            <label className="checkrow">
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
              />
              {t("I reviewed the exact material above.", "我已核对上方的确切内容。")}
            </label>
            <button
              className="primary"
              disabled={live.busy || !consent || checked.length !== records.length || !!live.error}
              onClick={() => live.step(checked)}
            >
              {v.next === "triage"
                ? t(`Authorize ${v.agent} triage`, `授权 ${v.agent} 分流`)
                : t(...actions[v.next])}
            </button>
          </>
        )}
        {live.error && (
          <p className="danger" role="alert">
            {live.error}
          </p>
        )}
        {live.busy && (
          <p role="status">{t("Waiting for the local controller…", "等待本地 Controller…")}</p>
        )}
      </div>
    </aside>
  );
}
