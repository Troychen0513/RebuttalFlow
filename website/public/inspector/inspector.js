const $ = (s) => document.querySelector(s),
  root = $("#view"),
  ns = "http://www.w3.org/2000/svg";
const val = (o) => Object.values(o || {}),
  pairs = (o) => Object.entries(o || {});
const make = (tag, text = "", cls = "") => {
  const n = document.createElement(tag);
  n.className = cls;
  n.textContent = text;
  return n;
};
const box = (cls, ...els) => {
  const n = make("div", "", cls);
  n.append(...els);
  return n;
};
const label = (t, c = "") => make("span", t, "tag " + c);
const icon = (name) => {
  const s = document.createElementNS(ns, "svg"),
    u = document.createElementNS(ns, "use");
  u.setAttribute("href", "/icons.svg#" + name);
  s.append(u);
  s.setAttribute("aria-hidden", "true");
  return s;
};
function btn(title, fn, symbol = "", primary = false) {
  const n = make("button", title, primary ? "primary" : "");
  if (symbol) n.prepend(icon(symbol));
  n.onclick = () =>
    Promise.resolve()
      .then(fn)
      .catch((e) => notice(e.message));
  return n;
}
const section = (title, ...els) => box("pane", make("h2", title), ...els);
const sheet = (els, empty) =>
  box("sheet", ...(els.length ? els : [make("p", empty, "row muted")]));
const row = (...els) => box("row", ...els);
const bar = (...els) => box("bar", ...els);
const notice = (text, ok = false) => {
  const n = $("#notice");
  n.hidden = !text;
  n.className = ok ? "success" : "";
  n.textContent = text;
};
let w,
  view = "board",
  group = "Reviewer",
  decision,
  selected,
  report,
  preview;
async function api(name, body) {
  const r = await fetch(
    "/api/" + name,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  const v = await r.json();
  if (!r.ok) throw Error(v.error || "Request failed");
  return v;
}
function copy(cmd) {
  const b = btn(
    "",
    async () => {
      await navigator.clipboard.writeText(cmd);
      notice("Copied: " + cmd, true);
    },
    "Copy",
  );
  b.title = "Copy: " + cmd;
  b.setAttribute("aria-label", b.title);
  return b;
}
function inspect(title, ...els) {
  $("#details").replaceChildren(make("h2", title), ...els);
  $("#detail").showModal();
}
function ask(title, summary, action, payload) {
  decision = { action, payload };
  $("#decisionTitle").textContent = title;
  $("#selection").textContent = summary;
  $("#decisionForm").reset();
  $("#decision").showModal();
}
$("#decisionForm").onsubmit = async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  const name = f.get("actor").trim(),
    reason = f.get("reason").trim();
  if (!name || !reason) return;
  try {
    await api(decision.action, {
      ...decision.payload,
      actor: "human:" + name.replace(/^human:/, ""),
      reason,
    });
    $("#decision").close();
    await refresh();
    notice("Decision recorded.", true);
  } catch (err) {
    $("#decision").close();
    notice(err.message);
  }
};
$("#cancel").onclick = () => $("#decision").close();
$("#close").onclick = () => $("#detail").close();
function stats() {
  const p = w.progress;
  return box(
    "stats",
    ...[
      ["Issues", p.issues.total],
      ["Plan", p.plan.strategies],
      [
        "Evidence & edits",
        p.evidence_and_edits.results + p.evidence_and_edits.edits,
      ],
      ["Replies", p.replies.drafts],
    ].map(([k, v]) => box("metric", make("small", k), make("b", v))),
  );
}
function nextActions() {
  return sheet(
    w.next_actions.map((a) =>
      row(
        box(
          "bar between",
          bar(
            label(
              a.priority,
              a.priority === "gate_required"
                ? "warm"
                : a.priority === "blocker"
                  ? "bad"
                  : "",
            ),
            make("strong", a.target),
          ),
          copy(a.command),
        ),
        make("p", a.label),
      ),
    ),
    "No open actions.",
  );
}
function planPanel() {
  const controls = [],
    items = [];
  for (const [kind, pins] of pairs(w.proposed))
    for (const [id, v] of pairs(pins)) {
      const cb = make("input");
      cb.type = "checkbox";
      cb.checked = true;
      const el = make("label");
      el.append(
        cb,
        document.createTextNode(" " + kind + " · " + id + " (v" + v + ")"),
      );
      controls.push([cb, kind, id, v]);
      items.push(el);
    }
  const confirm = btn(
    "Confirm selected plan",
    () => {
      const plan = { issues: {}, clusters: {}, strategies: {} };
      for (const [cb, k, id, v] of controls) if (cb.checked) plan[k][id] = v;
      const ids = Object.values(plan).flatMap(Object.keys);
      if (!ids.length) throw Error("Select at least one proposal.");
      ask("Gate 1 · Confirm plan", ids.join(", "), "confirm-plan", { plan });
    },
    "Check",
    true,
  );
  confirm.disabled = !items.length;
  return section(
    "Gate 1 · Plan",
    sheet(items, "No plan proposals awaiting confirmation."),
    bar(
      confirm,
      copy(
        'rebuttal plan confirm --all-proposed --actor human:NAME --reason "Reviewed plan"',
      ),
    ),
  );
}
function board() {
  const g = make("select");
  for (const k of ["Reviewer", "Cluster"]) {
    const o = make("option", k);
    g.append(o);
  }
  g.value = group;
  g.setAttribute("aria-label", "Group issues by");
  g.onchange = () => {
    group = g.value;
    render();
  };
  const groups = new Map();
  for (const i of val(w.issues)) {
    const k =
      group === "Reviewer" ? i.review_id : i.cluster_id || "Unclustered";
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(i);
  }
  const issues = box(
    "pane",
    box("bar between", make("h2", "Reviewer issues"), g),
  );
  for (const [k, ls] of groups) {
    issues.append(
      make("h3", k),
      sheet(
        ls.map((i) => {
          const s =
            w.strategies[i.active_strategy_id] ||
            val(w.strategies).find(
              (x) => x.status === "proposed" && x.issue_ids.includes(i.id),
            );
          return row(
            bar(
              make("strong", i.id),
              label(i.review_id, "blue"),
              label(s?.strategy_type || i.route || "Unplanned"),
              ...w.stale
                .filter(
                  (x) => x.entity_type === "issue" && x.entity_id === i.id,
                )
                .map((x) => label(x.reason, "bad")),
              btn("Details", () =>
                inspect(
                  i.id,
                  make("blockquote", i.original_quote),
                  make("p", i.concern),
                  make("pre", JSON.stringify(i, null, 2)),
                  copy("rebuttal issue show " + i.id),
                ),
              ),
            ),
            box(
              "pair",
              make("blockquote", i.original_quote),
              box("", make("h4", i.summary), make("p", i.concern)),
            ),
          );
        }),
        "",
      ),
    );
  }
  if (!groups.size)
    issues.append(make("p", "No reviewer issues yet.", "muted"));
  return box(
    "",
    stats(),
    box(
      "columns",
      issues,
      box(
        "pane",
        section("Next actions", nextActions()),
        planPanel(),
        section(
          "Recent decisions & events",
          sheet(
            w.events.map((e) =>
              row(
                make("small", e.actor),
                make("p", e.type + " · " + e.id + " · " + e.operation),
              ),
            ),
            "No events.",
          ),
        ),
      ),
    ),
  );
}
async function impactPreview(kind, id) {
  const r = await api("impact", { entity_type: kind, entity_id: id });
  selected = { kind, id, r };
  render();
}
function impact() {
  const stores = [
    ...val(w.evidence).map((e) =>
      row(
        bar(
          make("strong", e.evidence_id),
          label(e.provenance_kind, e.external_source ? "blue" : ""),
        ),
        make(
          "p",
          e.environment_note ||
            e.external_source?.environment_note ||
            e.interpretation,
        ),
        make("pre", JSON.stringify(e.metrics, null, 2)),
        btn(
          "Impact preview",
          () => impactPreview("evidence", e.evidence_id),
          "Network",
        ),
      ),
    ),
    ...val(w.runs).map((r) =>
      row(
        bar(make("strong", r.run_id), label("local_controlled")),
        make("p", r.status + " · " + r.task_id),
      ),
    ),
  ];
  const edits = val(w.changes).map((m) =>
    row(
      bar(make("strong", m.change_id), label(m.source_mode), label(m.status)),
      make("p", m.summary),
      make(
        "pre",
        w.diffs[m.diff_ref] ||
          m.changed_paths.join(", ") ||
          "Manual note · no Git diff",
      ),
      btn(
        "Impact preview",
        () => impactPreview("manuscript_change", m.change_id),
        "Network",
      ),
    ),
  );
  const pivots = val(w.reevaluations).map((r) =>
    row(
      bar(
        make("strong", r.reevaluation_id),
        label(r.verdict, "warm"),
        label(r.status),
      ),
      make("p", r.rationale),
      make(
        "p",
        pairs(r.claim_impacts)
          .map(([k, v]) => k + ": " + v)
          .join(", "),
      ),
      ...(r.status === "proposed"
        ? [
            btn(
              "Confirm adaptation",
              () =>
                ask(
                  "Gate 2 · Confirm adaptation",
                  r.rationale +
                    " · " +
                    r.strategy_id +
                    " → " +
                    (r.proposed_strategy_id || r.verdict),
                  "confirm-adaptation",
                  {
                    reevaluation_id: r.reevaluation_id,
                    expected_version: r.version,
                  },
                ),
              "Check",
              true,
            ),
          ]
        : []),
    ),
  );
  const r = selected?.r;
  const panel = r
    ? box(
        "sheet",
        row(
          make("strong", selected.id),
          make("p", r.affected_reviewers.join(" · ")),
        ),
        ...r.impacted_items.map((i) =>
          row(
            bar(label(i.entity_type), make("strong", i.entity_id)),
            make("small", i.action_required),
          ),
        ),
        ...r.potential_conflicts.map((v) => make("p", v, "alert")),
      )
    : make("p", "No result selected.", "muted");
  const chains = val(w.strategies).map((s) =>
    row(
      bar(
        make("strong", s.strategy_id),
        label(s.strategy_type),
        label(s.status, s.status === "superseded" ? "warm" : ""),
      ),
      make(
        "p",
        s.supersedes_strategy_id
          ? s.supersedes_strategy_id + " (superseded) → " + s.strategy_id
          : s.rationale,
      ),
    ),
  );
  return box(
    "columns",
    box(
      "pane",
      section("Results & runs", sheet(stores, "No results recorded.")),
      section("Manuscript edits", sheet(edits, "No manuscript edits.")),
      section("Strategy history", sheet(chains, "No strategies.")),
    ),
    box(
      "pane",
      section("Impact preview", panel),
      section(
        "Gate 2 · Evidence decisions",
        sheet(pivots, "No proposals awaiting a decision."),
      ),
    ),
  );
}
function review() {
  const blockers = w.stale.filter((x) => x.entity_type === "response_block"),
    drafts = val(w.drafts);
  const checklist = [
    [
      "All reviewer issues mapped",
      w.progress.issues.total > 0 &&
        w.progress.issues.total === w.progress.replies.covered_issues,
    ],
    ["No open evidence decisions", !Object.keys(w.pending_decisions).length],
    ["Current drafts and bindings", !w.stale_count],
    [
      "Passing deterministic audit",
      report?.passed === true ||
        w.audit?.findings.every((f) => f.level !== "FAIL"),
    ],
  ];
  const previewBtn = btn(
    "Preview submission",
    async () => {
      preview = await api("preview", {});
      render();
    },
    "ScanLine",
  );
  const exportBtn = btn(
    "Export Markdown",
    async () => {
      const res = await api("export", {});
      notice("Exported to " + res.export.output, true);
    },
    "Download",
    true,
  );
  exportBtn.disabled = previewBtn.disabled = !!(
    w.stale_count ||
    !drafts.length ||
    Object.keys(w.pending_decisions).length
  );
  const cards = drafts.map((d) =>
    box(
      "reply",
      bar(make("h3", d.target_reviewer), label("v" + d.version)),
      ...blockers
        .filter((x) => x.entity_id === d.block_id)
        .map((x) => label(x.reason, "bad")),
      make("p", d.text, "prose"),
      bar(
        ...[...d.evidence_ids, ...d.manuscript_change_ids].map((k) =>
          label(k, "blue"),
        ),
      ),
      btn("Draft history", () =>
        inspect(
          d.target_reviewer + " · History",
          ...w.history[d.block_id].map((h) =>
            box("", make("h3", "Version " + h.version), make("pre", h.diff)),
          ),
        ),
      ),
    ),
  );
  return box(
    "",
    section("Reviewer replies", box("replygrid", ...cards)),
    ...blockers.map((x) =>
      make("p", x.entity_id + " · " + x.reason + " · " + x.source_id, "alert"),
    ),
    box(
      "columns",
      section(
        "Consistency audit",
        btn(
          "Run audit",
          async () => {
            report = await api("audit", {});
            await refresh(false);
          },
          "ScanLine",
        ),
        sheet(
          (report?.findings || w.audit?.findings || []).map((f) =>
            row(
              bar(
                label(
                  f.level,
                  f.level === "FAIL" ? "bad" : f.level === "WARN" ? "warm" : "",
                ),
                make("strong", f.target),
              ),
              make("p", f.message),
            ),
          ),
          "No stored audit.",
        ),
      ),
      section(
        "Gate 3 · Before sign-off",
        sheet(
          checklist.map(([t, ok]) =>
            row(
              bar(
                label(ok ? "Checked" : "Pending", ok ? "" : "warm"),
                make("span", t),
              ),
            ),
          ),
          "",
        ),
        bar(previewBtn, exportBtn),
        make(
          "small",
          "Local copies only. Publication requires a separately approved content hash.",
        ),
      ),
    ),
    ...(preview
      ? [
          section(
            "Local submission preview",
            ...preview.replies.map((d) =>
              row(
                make("h3", d.reviewer),
                make("p", d.text, "prose"),
                make("pre", d.registered_sha256),
              ),
            ),
          ),
        ]
      : []),
  );
}
function render() {
  document
    .querySelectorAll("[data-view]")
    .forEach((b) =>
      b.setAttribute(
        "aria-current",
        b.dataset.view === view ? "page" : "false",
      ),
    );
  root.replaceChildren({ board, impact, review }[view]());
}
async function refresh(clear = true) {
  w = await api("workspace");
  if (clear) {
    report = null;
    preview = null;
    selected = null;
  }
  $("#title").textContent = w.project?.paper_title || w.folder;
  const date = w.project?.deadline;
  $("#deadline").textContent = date
    ? "Due " +
      new Date(date).toLocaleDateString() +
      " · " +
      Math.ceil((Date.parse(date) - Date.now()) / 86400000) +
      " days"
    : "";
  render();
}
document.querySelectorAll("[data-view]").forEach(
  (b) =>
    (b.onclick = () => {
      view = b.dataset.view;
      notice("");
      render();
    }),
);
$("#reload").onclick = () => refresh().catch((e) => notice(e.message));
refresh().catch((e) => notice(e.message));
