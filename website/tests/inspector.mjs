import assert from "node:assert/strict";
import { spawn, execFileSync } from "node:child_process";
import { mkdtemp, writeFile, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { createInterface } from "node:readline";

export async function verifyInspector(browser, shots) {
  const root = await mkdtemp(join(tmpdir(), "rf-inspector-"));
  const bin =
    process.env.REBUTTAL_BIN ||
    fileURLToPath(new URL("../../.venv/bin/rebuttal", import.meta.url));
  const cli = (...args) =>
    JSON.parse(
      execFileSync(bin, ["--project-dir", root, "--json", ...args], {
        encoding: "utf8",
      }),
    );
  const file = async (name, data) => {
    const path = join(root, name);
    await writeFile(
      path,
      typeof data === "string" ? data : JSON.stringify(data),
    );
    return path;
  };
  const snap = cli(
    "review",
    "import-text",
    await file(
      "reviews.md",
      "# R1\nDoes the result hold under disorder?\n# R3\nIs the gain stable across seeds?",
    ),
  );
  const issues = ["R1", "R3"].map((r, i) => ({
    id: r + "-Q",
    review_id: r,
    source_note_id: "local-" + r,
    original_quote: i
      ? "Is the gain stable across seeds?"
      : "Does the result hold under disorder?",
    summary: i ? "Seed stability" : "Ordering robustness",
    concern: "Check the generality of the observed gain.",
    type: "clarification",
    route: "clarification",
    response_strategy: "Compare held-out conditions",
  }));
  const ids = issues.map((i) => i.id);
  const strategy = {
    strategy_id: "S1",
    issue_ids: ids,
    strategy_type: "analysis",
    cluster_id: "Scope",
    rationale: "Compare ordered and shuffled inputs.",
    expected_outcome: "Stable gain",
  };
  cli(
    "plan",
    "propose",
    "--file",
    await file("plan.json", {
      snapshot_id: snap.snapshot_id,
      issues,
      strategies: [strategy],
      clusters: [
        {
          cluster_id: "Scope",
          title: "Robustness",
          summary: "Shared concern",
          issue_ids: ids,
        },
      ],
    }),
  );
  const proc = spawn(bin, ["ui", "--project-dir", root, "--port", "0"], {
    stdio: ["ignore", "pipe", "inherit"],
  });
  const closed = new Promise((resolve) => proc.once("exit", resolve));
  const ctx = await browser.newContext({
    viewport: { width: 1280, height: 820 },
  });
  try {
    const lines = createInterface({ input: proc.stdout });
    const [first] = await Promise.race([
      new Promise((r) => lines.once("line", (l) => r([l]))),
      closed.then(() => {
        throw Error("Inspector exited before startup");
      }),
    ]);
    const origin = first.match(/http:\/\/127\.0\.0\.1:\d+/)[0];
    const page = await ctx.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto(origin);
    await page.getByText("Ordering robustness", { exact: true }).waitFor();
    async function confirm(button) {
      await page.getByRole("button", { name: button, exact: true }).click();
      await page.getByLabel("Author name").fill("offline-tester");
      await page.getByLabel("Decision reason").fill("Reviewed synthetic case");
      await page.getByRole("button", { name: "Confirm decision" }).click();
      await page.getByText("Decision recorded.", { exact: true }).waitFor();
    }
    await confirm("Confirm selected plan");
    if (shots)
      await page.screenshot({ path: join(shots, "inspector-board.png") });
    const draft = async (r, s, v) => {
      const i = cli("issue", "show", r + "-Q");
      cli(
        "draft",
        "generate",
        "--file",
        await file("draft.json", {
          block_id: r,
          target_reviewer: r,
          issue_ids: [i.id],
          issue_versions: { [i.id]: i.version },
          strategy_ids: [s],
          text: v
            ? "The shuffled condition is a counterexample."
            : "We will compare both conditions.",
        }),
        "--expected-version",
        String(v),
        "--actor",
        "agent:test",
        "--reason",
        "Revise response",
      );
    };
    await draft("R1", "S1", 0);
    await draft("R3", "S1", 0);
    cli(
      "claim",
      "register",
      "--file",
      await file("claim.json", {
        claim_id: "C001",
        statement: "Generalizes",
        paper_location: "Intro",
        claim_type: "empirical",
        confidence_status: "hypothesis",
      }),
      "--expected-version",
      "0",
      "--actor",
      "agent:test",
      "--reason",
      "Classify",
    );
    cli(
      "evidence",
      "import",
      "--file",
      await file("result.csv", "condition,gain\nshuffled,-1\n"),
      "--issue",
      "R1-Q",
      "--actor",
      "agent:test",
      "--claim-impacts",
      await file("effects.json", { C001: "refutes" }),
    );
    cli(
      "plan",
      "propose",
      "--file",
      await file("pivot.json", {
        strategies: [
          {
            ...strategy,
            strategy_id: "S2",
            supersedes_strategy_id: "S1",
            strategy_type: "limitation",
          },
        ],
      }),
    );
    cli(
      "adapt",
      "propose",
      "--file",
      await file("adapt.json", {
        reevaluation_id: "A",
        strategy_id: "S1",
        strategy_version: 2,
        trigger_evidence_ids: ["E001"],
        claim_impacts: { C001: "refutes" },
        proposed_strategy_id: "S2",
        verdict: "needs_strategy_pivot",
        rationale: "Limit claims to ordered inputs.",
      }),
      "--actor",
      "agent:test",
    );
    await page.getByLabel("Refresh project").click();
    await page
      .getByRole("button", { name: "Impact & Evidence", exact: true })
      .click();
    await page.getByText("external_import", { exact: true }).waitFor();
    await page
      .getByRole("button", { name: "Impact preview", exact: true })
      .click();
    await page.getByText("R1 · R3", { exact: true }).waitFor();
    await confirm("Confirm adaptation");
    await page.getByText("S1 (superseded) → S2", { exact: true }).waitFor();
    if (shots)
      await page.screenshot({ path: join(shots, "inspector-impact.png") });
    await draft("R1", "S2", 1);
    await page.getByLabel("Refresh project").click();
    await page
      .getByRole("button", { name: "Review & Submit", exact: true })
      .click();
    await page.getByText("cross_reviewer_drift", { exact: true }).waitFor();
    assert(
      await page.getByRole("button", { name: "Export Markdown" }).isDisabled(),
    );
    await page.getByRole("button", { name: "Run audit" }).click();
    await page
      .getByText("Refresh this response after E001.", { exact: true })
      .first()
      .waitFor();
    await page.setViewportSize({ width: 375, height: 812 });
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    if (shots)
      await page.screenshot({
        path: join(shots, "inspector-drift-mobile.png"),
      });
    await draft("R3", "S2", 1);
    await page.getByLabel("Refresh project").click();
    await page.getByRole("button", { name: "Run audit" }).click();
    await page.getByRole("button", { name: "Preview submission" }).click();
    await page
      .getByRole("heading", { name: "Local submission preview" })
      .waitFor();
    await page.getByRole("button", { name: "Export Markdown" }).click();
    const msg = await page
      .getByRole("status")
      .filter({ hasText: "Exported to" })
      .innerText();
    assert.match(
      await readFile(join(msg.replace("Exported to ", ""), "R3.md"), "utf8"),
      /counterexample/,
    );
    assert.deepEqual(errors, []);
    console.log(
      "Persistent inspector: live Gate 1/2, cross-reviewer block, preview and reviewer exports verified.",
    );
  } finally {
    await ctx.close();
    proc.kill();
    await closed;
  }
}
