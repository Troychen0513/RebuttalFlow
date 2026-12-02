import { execFileSync } from "node:child_process";
import { mkdir, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { createInterface } from "node:readline";

export async function withTimeout(promise, ms, label) {
  let timer;
  try {
    return await Promise.race([promise, new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error(`${label} timed out after ${ms}ms`)), ms);
    })]);
  } finally { clearTimeout(timer); }
}

export function runCommand(file, args, options = {}) {
  return execFileSync(file, args, {
    encoding: "utf8", timeout: 60_000, killSignal: "SIGKILL", ...options,
  });
}

export async function waitForInspector(proc, timeout = 15_000) {
  const lines = createInterface({ input: proc.stdout });
  let onLine, onExit, onError;
  try {
    return await withTimeout(new Promise((resolve, reject) => {
      onLine = line => {
        const match = line.match(/http:\/\/127\.0\.0\.1:\d+/);
        if (match) resolve(match[0]);
      };
      onExit = (code, signal) => reject(new Error(`Inspector exited before startup (${code ?? signal})`));
      onError = reject;
      lines.on("line", onLine);
      proc.once("exit", onExit);
      proc.once("error", onError);
    }), timeout, "Inspector startup");
  } finally {
    lines.close();
    proc.off("exit", onExit);
    proc.off("error", onError);
  }
}

export async function stopProcess(proc, timeout = 5_000) {
  if (!proc?.pid || proc.exitCode !== null || proc.signalCode !== null) return;
  let onExit;
  const closed = new Promise(resolve => { onExit = resolve; proc.once("exit", onExit); });
  try {
    proc.kill("SIGTERM");
    try { await withTimeout(closed, timeout, "Inspector shutdown"); }
    catch {
      proc.kill("SIGKILL");
      await withTimeout(closed, timeout, "Inspector forced shutdown");
    }
  } finally { proc.off("exit", onExit); }
}

export async function prepareContext(ctx) {
  ctx.setDefaultTimeout(15_000);
  ctx.setDefaultNavigationTimeout(15_000);
  if (process.env.UI_ARTIFACT_DIR) {
    await ctx.tracing.start({ screenshots: true, snapshots: true, sources: true });
  }
}

export async function saveFailure(contexts, error, name, details = {}) {
  if (!process.env.UI_ARTIFACT_DIR) return;
  const dir = join(process.env.UI_ARTIFACT_DIR, name);
  const attempt = async (label, action) => {
    try { await withTimeout(Promise.resolve().then(action), 10_000, label); }
    catch (failure) { console.error(`Could not save ${label}:`, failure); }
  };
  try { await mkdir(dir, { recursive: true }); }
  catch (failure) { console.error("Could not create UI artifact directory:", failure); return; }
  await attempt("error details", () => writeFile(join(dir, "error.txt"),
    `${error.stack || error}\n\n${JSON.stringify(details, null, 2)}\n`));
  for (const [i, ctx] of contexts.entries()) {
    for (const [j, page] of ctx.pages().entries()) {
      await attempt(`screenshot ${i}-${j}`, () => page.screenshot({
        path: join(dir, `page-${i}-${j}.png`), timeout: 5_000,
      }));
    }
    await attempt(`trace ${i}`, () => ctx.tracing.stop({ path: join(dir, `trace-${i}.zip`) }));
  }
}

export async function cleanup(actions, primaryError) {
  const failures = [];
  for (const action of actions) {
    try { await withTimeout(Promise.resolve().then(action), 15_000, "UI cleanup"); }
    catch (error) { failures.push(error); console.error("UI cleanup failed:", error); }
  }
  if (failures.length && !primaryError) throw new AggregateError(failures, "UI cleanup failed");
}
