import { useEffect, useState, useReducer, useRef } from "react";
import {
  Activity,
  ChevronRight,
  CircleHelp,
  FlaskConical,
  HardDrive,
  LockKeyhole,
  Play,
  RotateCcw,
  Terminal,
  Zap,
} from "lucide-react";
import { useText } from "../../data/i18n";
import {
  advance,
  automatic,
  digest,
  initial,
  phaseNode,
  type Fault,
  type Log,
} from "../../data/engine";
import { issues } from "../../data/trace";
import { Graph } from "./Graph";
import { Inspector } from "./Inspector";
import { LocalInspector, localOrigin, useLocal } from "./Live";
import { Command } from "../Controls";
import { FigureIcon } from "../FigureIcon";

const demoForum = "https://openreview.net/forum?id=OFFLINE-DEMO-NOT-A-SUBMISSION";

function EventFields({ event }: { event: Log }) {
  const { entity_id, old_state, new_state, payload } = event;
  const tone = /blocked|tampered|reject|fail/i.test(new_state)
    ? "danger"
    : /gate|revise|pending/i.test(new_state)
      ? "warn"
      : /done|accept|pass|complete/i.test(new_state)
        ? "pass"
        : "";
  return (
    <code>
      {"{"}
      {Object.entries({ entity_id, old_state, new_state, payload })
        .filter(([, value]) => value !== undefined)
        .map(([key, value], i) => (
          <span key={key}>
            {i > 0 && ","}
            <span className="json-key">{JSON.stringify(key)}</span>:
            <span className={key === "new_state" ? "state-tag " + tone : undefined}>
              {JSON.stringify(value)}
            </span>
          </span>
        ))}
      {"}"}
    </code>
  );
}

function Console({ logs }: { logs: Log[] }) {
  const t = useText(),
    box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [logs]);
  return (
    <section className="console">
      <div className="panel-cap">
        <span>
          <Terminal size={15} />
          events.jsonl
        </span>
        <code>
          {logs.length} {t("events", "条事件")}
        </code>
      </div>
      <div ref={box} className="console-lines" role="log" aria-live="off" tabIndex={0}>
        {!logs.length ? (
          <p>
            <i className="lamp" /> {t("Waiting for workflow execution", "等待工作流执行")}
            <span className="cursor" />
          </p>
        ) : (
          logs.map((l, i) => (
            <div className="log-line" key={i}>
              <time>{l.timestamp.slice(11, 23)}</time>
              <b>{l.actor}</b>
              <EventFields event={l} />
            </div>
          ))
        )}
      </div>
    </section>
  );
}
type Props = { local: boolean; visible: boolean; setLocal: (v: boolean) => void };
export function WorkflowStudio({ local, setLocal, visible }: Props) {
  const t = useText(),
    [health, setHealth] = useState(false),
    [hint, setHint] = useState(false),
    [forum, setForum] = useState(""),
    [fault, setFault] = useState<Fault>("none");
  const [state, dispatch] = useReducer(advance, initial),
    [selected, pick] = useState(1),
    [checked, setChecked] = useState<string[]>([]),
    [error, setError] = useState("");
  const email = useRef<HTMLInputElement>(null),
    pw = useRef<HTMLInputElement>(null),
    epoch = useRef(0),
    live = useLocal();
  const phase = state.phase,
    active = local ? (live.view?.node ?? -1) : phase === "idle" ? -1 : phaseNode[phase],
    moving = local ? live.busy : automatic(phase);
  function send(type: Parameters<typeof advance>[1]["type"], hash?: string) {
    dispatch({ type, time: new Date().toISOString(), fault, hash });
  }
  useEffect(() => {
    // Only the bridge-served Studio can handle real credentials. Hosted sandboxes never probe loopback.
    if (location.origin === localOrigin)
      fetch("/api/health", { cache: "no-store" })
        .then((r) => r.json())
        .then((h) => {
          const ready = h.ok && h.mode === "local_bridge";
          setHealth(ready);
          if (ready && location.hash === "#local") {
            pick(0);
            setLocal(true);
          }
        })
        .catch(() => setHealth(false));
  }, []);
  useEffect(() => {
    if (active >= 0) pick(active);
  }, [active, phase]);
  useEffect(() => {
    if (
      (phase === "gate1" || phase === "gate2" || phase === "blocked") &&
      matchMedia("(max-width:600px)").matches
    )
      document.querySelector(".inspector")?.scrollIntoView({ block: "start" });
  }, [phase]);
  useEffect(() => {
    if (!automatic(phase) || local) return;
    const timer = setTimeout(
      () => dispatch({ type: "tick", time: new Date().toISOString(), fault }),
      phase === "evidence" ? 150 : phase === "revise" ? 1050 : 680,
    );
    return () => clearTimeout(timer);
  }, [phase, state.replayed, fault, local]);
  function reset() {
    epoch.current++;
    send("reset");
    pick(1);
    setChecked([]);
    setFault("none");
    setError("");
    live.reset();
    setForum("");
    if (email.current) email.current.value = "";
    if (pw.current) pw.current.value = "";
  }
  function mode(on: boolean) {
    if (on && !health) {
      setHint(!hint);
      return;
    }
    if (local !== on) {
      reset();
      pick(on ? 0 : 1);
      setLocal(on);
    }
    setHint(false);
  }
  function demo() {
    setForum(demoForum);
  }
  async function approval(tamper: boolean) {
    const generation = epoch.current,
      text = issues[0].dry.payload.note.content.rebuttal.value;
    try {
      const hash = await digest(text + (tamper ? "!" : ""));
      if (epoch.current === generation) send(tamper ? "tamper" : "approve", hash);
    } catch {
      setError(t("SHA-256 needs HTTPS or localhost.", "SHA-256 需要 HTTPS 或 localhost。"));
    }
  }
  const locked = local ? live.busy || !!live.view : phase !== "idle";
  const status = local ? (live.error ? "blocked" : (live.view?.next ?? "idle")) : phase;
  const gate = ["gate1", "gate2"].includes(phase) && !local,
    blocked = ["tampered", "blocked"].includes(status);
  return (
    <section id="playground" className="workspace">
      <div className="workspace-head">
        <div>
          <span className="work-icon">
            <FigureIcon name="controller" />
          </span>
          <h2>{t("Rebuttal pipeline", "论文回复流水线")}</h2>
        </div>
        <div className="seg modes">
          <button aria-pressed={!local} disabled={live.busy} onClick={() => mode(false)}>
            <FlaskConical size={14} />
            {t("Sandbox Demo", "沙盒演练")}
          </button>
          <button
            aria-pressed={local}
            title="127.0.0.1:8765"
            disabled={live.busy}
            onClick={() => mode(true)}
          >
            <HardDrive size={14} />
            {t("Local Live", "本地实跑")}
            {health && <i className="lamp passed" />}
          </button>
        </div>
      </div>
      {hint && (
        <div className="bridge-hint">
          <CircleHelp size={16} />
          <span>
            {t(
              "Start the bridge, then open the loopback Studio.",
              "启动 Bridge 后，打开本机 Studio。",
            )}
          </span>
          <Command command="python website/bridge/server.py" />
          <a href={localOrigin + "/#local"}>{t("Open 127.0.0.1:8765", "打开 127.0.0.1:8765")}</a>
        </div>
      )}
      <form
        autoComplete="off"
        className="launch"
        onSubmit={(e) => {
          e.preventDefault();
          if (locked) return;
          if (local) {
            const username = email.current,
              password = pw.current;
            if (!username || !password) return;
            const a = username.value,
              b = password.value;
            username.value = password.value = "";
            void live.start(forum, a, b);
          } else {
            setForum(demoForum);
            send("start");
          }
        }}
      >
        <div className={local ? "fields" : "fields sandbox-fields"}>
          <label className="forum">
            {t("OpenReview Forum URL", "OpenReview 论坛链接")}
            <span className="input-line">
              <input
                type="url"
                placeholder="https://openreview.net/forum?id=YOUR_FORUM_ID"
                required={local}
                value={forum}
                onChange={(e) => setForum(e.target.value)}
                disabled={locked}
              />
              {!local && (
                <button type="button" disabled={locked} onClick={demo}>
                  {t("Load Demo", "载入示例")}
                </button>
              )}
            </span>
          </label>
          {local && visible && (
            <>
              <label>
                {t("OpenReview email", "OpenReview 邮箱")}
                <input
                  ref={email}
                  type="email"
                  autoComplete="off"
                  placeholder="name@example.org"
                  required
                  disabled={locked}
                />
              </label>
              <label>
                {t("Password", "密码")}
                <input
                  ref={pw}
                  type="password"
                  autoComplete="new-password"
                  placeholder="••••••••"
                  required
                  disabled={locked}
                />
              </label>
            </>
          )}
        </div>
        <div className="launch-actions">
          <button className="primary" disabled={locked} type="submit">
            <Play size={14} fill="currentColor" />
            {moving ? t("Running…", "运行中…") : t("Run Workflow", "运行工作流")}
          </button>
          <label className="fault-select" id="guardrails">
            <Zap size={15} />
            <span className="sr">{t("Fault Injection", "故障注入")}</span>
            <select
              value={fault}
              disabled={local || blocked || phase === "done"}
              onChange={(e) => setFault(e.target.value as Fault)}
            >
              <option value="none">{t("Fault Injection: None", "故障注入：无")}</option>
              <option value="FI-09">
                {t("FI-09 · Tamper after approval", "FI-09 · 审批后篡改")}
              </option>
              <option value="FI-07">
                {t("FI-07 · Edit sensitive path", "FI-07 · 修改敏感路径")}
              </option>
              <option value="FI-10">{t("FI-10 · Read credentials", "FI-10 · 读取凭证")}</option>
            </select>
          </label>
          <button
            className="reset"
            type="button"
            disabled={live.busy}
            onClick={reset}
            aria-label={t("Reset", "重置")}
            title={t("Reset", "重置")}
          >
            <RotateCcw size={14} />
            <span>{t("Reset", "重置")}</span>
          </button>
          <small className="privacy">
            <LockKeyhole size={12} />
            {local
              ? t(
                  "Login goes only to OpenReview via local memory; never to agents.",
                  "仅通过本机内存向 OpenReview 登录；不传给 Agent。",
                )
              : t("Sandbox inputs never leave this browser.", "沙盒输入不会离开浏览器。")}
          </small>
        </div>
      </form>
      <div className="studio-body">
        <Graph
          selected={selected}
          active={active}
          done={status === "done"}
          blocked={blocked}
          paused={
            gate || (local && !live.busy && ["confirm_issues", "approve_dry_run"].includes(status))
          }
          loop={phase === "revise" || phase === "author_v2"}
          moving={moving}
          visited={local ? Object.keys(live.history).map(Number) : undefined}
          pick={(i) => {
            pick(i);
            if (matchMedia("(max-width:600px)").matches)
              document.querySelector(".inspector")?.scrollIntoView({ block: "start" });
          }}
        />
        {local ? (
          <LocalInspector live={live} selected={selected} />
        ) : (
          <Inspector
            key={state.logs.length === 0 ? "idle" : "run"}
            node={selected}
            state={state}
            checked={checked}
            setChecked={setChecked}
            confirm={() => send("confirm")}
            sign={() => approval(phase === "gate2" && fault === "FI-09")}
            tamper={() => approval(true)}
          />
        )}
      </div>
      <div className={"status-line " + (blocked ? "danger" : gate ? "warn" : "")} role="status">
        <span>
          <Activity size={14} />{" "}
          {local
            ? t("Local controller", "本机控制器")
            : t("Offline Simulation Fixture", "离线模拟演练")}
          <ChevronRight size={12} />
          <code>{status}</code>
        </span>
        {gate && selected !== active ? (
          <button onClick={() => pick(active)}>{t("Review pending gate", "查看待确认审批")}</button>
        ) : (
          <small>
            {local
              ? t("Design-only · no live publish", "仅生成设计 · 不发布")
              : t("simulated observations, not paper results", "仿真演练观测，非论文指标")}
          </small>
        )}
      </div>
      {error && <p role="alert">{error}</p>}
      <Console logs={local ? live.logs : state.logs} />
    </section>
  );
}
