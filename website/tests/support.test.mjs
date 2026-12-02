import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import test from "node:test";
import { runCommand, stopProcess, waitForInspector } from "./support.mjs";

test("a CLI ignoring SIGTERM is forcibly stopped at its deadline", { timeout: 5_000 }, () => {
  const start = Date.now();
  assert.throws(() => runCommand(process.execPath, ["-e",
    'process.on("SIGTERM", () => {}); setInterval(() => {}, 1000)',
  ], { timeout: 200 }), error => error.code === "ETIMEDOUT" && error.signal === "SIGKILL");
  assert(Date.now() - start < 4_000);
});

test("an inspector that never announces its URL times out and is killed", { timeout: 6_000 }, async () => {
  const proc = spawn(process.execPath, ["-e",
    'process.on("SIGTERM", () => {}); console.log("starting"); setInterval(() => {}, 1000)',
  ], { stdio: ["ignore", "pipe", "pipe"] });
  try {
    await assert.rejects(waitForInspector(proc, 1_000), /Inspector startup timed out/);
  } finally { await stopProcess(proc, 1_000); }
  assert.equal(proc.signalCode, "SIGKILL");
});
