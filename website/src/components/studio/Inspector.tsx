import { useState } from "react";
import {
  ArrowRight,
  Braces,
  Check,
  Fingerprint,
  GitFork,
  LockKeyhole,
  ShieldAlert,
} from "lucide-react";
import { useText } from "../../data/i18n";
import { audit, disclaimer, issues } from "../../data/trace";
import { nodes, type State } from "../../data/engine";
import { NodeIcon } from "./Graph";
import { FigureIcon } from "../FigureIcon";

function RouteMap() {
  const t = useText();
  const routes = [
    ["clarify", t("Unclear term", "术语不清"), t("Clarify", "澄清说明")],
    ["edit", t("Wording issue", "表述问题"), t("Revise text", "修订原文")],
    ["test", t("Missing control", "缺少对照"), t("Plan a test", "设计实验")],
  ] as const;
  return (
    <div className="route-map">
      <div className="route-origin">
        <GitFork size={16} />
        {t("Confirmed issue", "已确认问题")}
      </div>
      <ul>
        {routes.map(([icon, from, to]) => (
          <li key={icon}>
            <FigureIcon name={icon} />
            <span>{from}</span>
            <ArrowRight size={13} />
            <strong>{to}</strong>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function Inspector({
  node,
  state,
  confirm,
  sign,
  tamper,
  checked,
  setChecked,
}: {
  node: number;
  state: State;
  confirm: () => void;
  sign: () => void;
  tamper: () => void;
  checked: string[];
  setChecked: (v: string[]) => void;
}) {
  const t = useText(),
    [q, setQ] = useState(0),
    [draft, setDraft] = useState<number | null>(null);
  const i = issues[q],
    phase = state.phase;
  const version = draft ?? (["author_v1", "revise"].includes(phase) ? 0 : 1);
  const before = i.excerpts[0],
    split = before.lastIndexOf(" ["),
    base = before.slice(0, split),
    refs = before.slice(split);
  const select = (
    <label className="issue-select">
      <span>{t("Issue", "问题")}</span>
      <select value={q} onChange={(e) => setQ(+e.target.value)}>
        {issues.map((r, n) => (
          <option key={r.key} value={n}>
            {r.key}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <aside className="inspector">
      <div className="panel-cap">
        <span>
          <Braces size={15} />
          {t("Node inspector", "节点检查器")}
        </span>
        <code>{String(node + 1).padStart(2, "0")} / 08</code>
      </div>
      <div className="inspect-scroll" key={node}>
        <div className="inspect-id">
          <NodeIcon index={node} />
          <code>{nodes[node].file}</code>
        </div>
        <h3>{t(...nodes[node].title)}</h3>
        {node === 0 && (
          <>
            {select}
            <div className="quote">
              <code>UNTRUSTED_REVIEW_DATA</code>
              <blockquote>{i.quote}</blockquote>
              <small>{i.dry.payload.note.replyto}</small>
            </div>
            <dl>
              <dt>{t("Reviewers", "评审")}</dt>
              <dd>3</dd>
              <dt>{t("Anchored issues", "原文锚定问题")}</dt>
              <dd>23</dd>
            </dl>
          </>
        )}
        {node === 1 && (
          <>
            <RouteMap />
            {select}
            <dl>
              <dt>{t("Fixture route", "示例所选路径")}</dt>
              <dd>{t("Empirical test", "实证检验")}</dd>
              <dt>{t("Cluster", "聚类")}</dt>
              <dd>{i.run.plan}</dd>
            </dl>
            <details>
              <summary>{t("Test hypothesis", "实验假设")}</summary>
              <p>{i.hypothesis}</p>
            </details>
            <small>
              {t("Scripted offline role, not a model call.", "离线脚本角色，不调用模型。")}
            </small>
          </>
        )}
        {node === 2 && (
          <>
            <p>
              {t(
                "Review the three featured issue anchors from the 23-issue fixture.",
                "请核对 23 个演练问题中的三个代表性原文锚点。",
              )}
            </p>
            {issues.map((r) => (
              <label key={r.key} className="checkrow">
                <input
                  type="checkbox"
                  disabled={phase !== "gate1"}
                  checked={checked.includes(r.key)}
                  onChange={(e) =>
                    setChecked(
                      e.target.checked ? [...checked, r.key] : checked.filter((x) => x !== r.key),
                    )
                  }
                />
                <span>
                  <b>{r.key}</b>
                  {r.quote}
                </span>
              </label>
            ))}
            <button
              className="primary"
              disabled={phase !== "gate1" || checked.length !== issues.length}
              onClick={confirm}
            >
              <Check size={15} />
              {t("Confirm & Resume", "确认并继续")}
            </button>
          </>
        )}
        {node === 3 && (
          <>
            {select}
            <pre>
              {[
                "status: protocol_locked",
                "protocol_hash: " + i.run.protocol_hash,
                "seeds: [" + i.seeds.join(", ") + "]",
                "allowed_edit_paths: [" + i.paths + "]",
                "gpu_count: 0",
              ].join("\n")}
            </pre>
            <small>
              {t(
                "Isolated Git worktree · 256 paired draws per seed",
                "独立 Git 工作树 · 每个种子 256 次配对抽样",
              )}
            </small>
            {phase === "blocked" && (
              <p className="danger">
                FI-07 · rejected_by_guard
                <br />
                needs_human_review
              </p>
            )}
          </>
        )}
        {node === 4 && (
          <>
            {select}
            <progress
              value={state.replayed}
              max={10}
              aria-label={t("Fixture replay", "演练重放")}
            />
            <small>
              {state.replayed} / 10 {t("locked experiments replayed", "个锁定实验已重放")}
            </small>
            <div className="bars">
              {i.conditions.map((cond, row) => (
                <div key={cond}>
                  <b>{cond}</b>
                  {(q === 0 ? ["bucket", "continuous"] : ["structured", "matched_ft"]).map(
                    (arm, j) => {
                      const v = i.values[row][i.arms.indexOf(arm)];
                      return (
                        <div className="bar-row" key={arm}>
                          <small>{arm}</small>
                          <i
                            style={{
                              width: v + "%",
                              background: j ? "var(--text-secondary)" : "var(--accent-primary)",
                            }}
                          />
                          <code>{v.toFixed(1)}%</code>
                        </div>
                      );
                    },
                  )}
                </div>
              ))}
            </div>
            <p>Execution ≠ Evidence ≠ Claim</p>
            <small>{disclaimer}</small>
          </>
        )}
        {node === 4 && (
          <details>
            <summary>
              {t("All controls", "全部对照")} · {i.run.evidence}
            </summary>
            <table className="evidence-table">
              <caption>
                {i.metric} · {t("three-seed mean", "三个种子的均值")}
              </caption>
              <thead>
                <tr>
                  <th>{t("Condition", "条件")}</th>
                  <th>{t("Arm", "方法")}</th>
                  <th>{t("Mean", "均值")}</th>
                </tr>
              </thead>
              <tbody>
                {i.conditions.flatMap((c, row) =>
                  i.arms.map((arm, col) => (
                    <tr key={c + arm}>
                      <td>{c}</td>
                      <td>{arm}</td>
                      <td>{i.values[row][col].toFixed(1)}%</td>
                    </tr>
                  )),
                )}
              </tbody>
            </table>
          </details>
        )}
        {node === 5 && (
          <>
            {select}
            <div className="seg">
              {[0, 1].map((v) => (
                <button key={v} aria-pressed={version === v} onClick={() => setDraft(v)}>
                  v{v + 1} · {i.critiques[v].verdict}
                </button>
              ))}
            </div>
            <div className="diff">
              <code>{base}</code>
              {version === 1 && (
                <ins>+ {i.excerpts[1].slice(base.length, -refs.length).trim()}</ins>
              )}
              <code>{refs}</code>
            </div>
            <pre>
              {JSON.stringify(
                { verdict: i.critiques[version].verdict, feedback: i.critiques[version].feedback },
                null,
                2,
              )}
            </pre>
          </>
        )}
        {node === 6 && (
          <>
            <small>--response-only</small>
            {audit.map((f) => (
              <div className="rule" key={f.rule + f.level}>
                <code>{f.rule.replace("_linter", "")}</code>
                <strong className={f.level === "PASS" ? "pass" : "warn"}>{f.level}</strong>
              </div>
            ))}
            <div className="rule">
              <code>version_sync</code>
              <small>{t("Skipped · no PDF", "跳过 · 无 PDF")}</small>
            </div>
          </>
        )}
        {node === 7 && (
          <>
            <p>
              {t(
                "One fixture approval binds the exact R1 reply. No post, no PDF, no consumed ticket.",
                "模拟审批绑定 R1 回复的确切内容。不发布，不生成 PDF，不消耗票据。",
              )}
            </p>
            <code className="hash">{issues[0].dry.content_hash}</code>
            {phase === "tampered" && (
              <div className="danger">
                <ShieldAlert size={16} /> content_hash_mismatch
                <code className="hash">{state.alteredHash}</code>approved → drafted
              </div>
            )}
            <button
              className="primary"
              disabled={!["gate2", "tampered"].includes(phase)}
              onClick={sign}
            >
              <Fingerprint size={15} />
              {phase === "tampered"
                ? t("Restore reviewed text & sign", "恢复原文并签发")
                : t("Sign Approval & Dry-Run", "签发审批并预演")}
            </button>
            <button className="minor" disabled={phase !== "gate2"} onClick={tamper}>
              <LockKeyhole size={14} />
              {t("Tamper 1 Char (FI-09)", "篡改一个字符 (FI-09)")}
            </button>
            {phase === "done" && (
              <>
                <strong className="pass">dry_run: true · published: 0</strong>
                <pre>{JSON.stringify(issues[0].dry, null, 2)}</pre>
              </>
            )}
          </>
        )}
      </div>
    </aside>
  );
}
