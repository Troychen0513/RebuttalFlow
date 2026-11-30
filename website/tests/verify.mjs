// Run after npm run build. Set BROWSER_CHANNEL=chrome to use installed Chrome.
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { readFile, mkdir } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const root = fileURLToPath(new URL("../dist/", import.meta.url));
const data = JSON.parse(await readFile(new URL("../src/data/fixture.json", import.meta.url)));
const prefix = "/RebuttalFlow/";
const mime = {
  html: "text/html",
  js: "application/javascript",
  css: "text/css",
  svg: "image/svg+xml",
  woff: "font/woff",
  woff2: "font/woff2",
};
const server = createServer(async (req, res) => {
  const path = new URL(req.url, "http://localhost").pathname;
  if (!path.startsWith(prefix)) {
    res.writeHead(404).end();
    return;
  }
  const file = path.slice(prefix.length) || "index.html";
  try {
    const bytes = await readFile(join(root, file));
    res
      .writeHead(200, { "content-type": mime[file.split(".").pop()] || "application/octet-stream" })
      .end(bytes);
  } catch {
    res.writeHead(404).end();
  }
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const origin = "http://127.0.0.1:" + server.address().port;
const errors = [],
  external = [];
let browser,
  traceStates = 0,
  copies = 0;
const shots = process.env.SCREENSHOT_DIR;
if (shots) await mkdir(shots, { recursive: true });

async function layout(page, label) {
  const overflow = await page.evaluate(() => ({
    page: document.documentElement.scrollWidth > innerWidth,
    elements: [...document.querySelectorAll("main *")]
      .filter((el) => {
        const r = el.getBoundingClientRect();
        return r.width > 0 && (r.right > innerWidth + 1 || r.left < -1);
      })
      .map((el) => el.tagName + "." + el.className)
      .slice(0, 4),
  }));
  assert.deepEqual(overflow, { page: false, elements: [] }, label);
}
async function copyCommands(page, parent) {
  for (const command of await parent.locator(".command").all()) {
    await command.locator("button").click();
    assert.equal(
      await page.evaluate(() => navigator.clipboard.readText()),
      await command.locator("code").textContent(),
    );
    copies++;
  }
}
async function checkTypography(page, lang) {
  const collisions = await page.locator(".plot > svg text").evaluateAll((nodes) =>
    nodes.flatMap((a, i) =>
      nodes
        .slice(i + 1)
        .filter((b) => {
          const p = a.getBoundingClientRect(),
            q = b.getBoundingClientRect();
          return (
            p.left < q.right + 2 &&
            p.right + 2 > q.left &&
            p.top < q.bottom + 2 &&
            p.bottom + 2 > q.top
          );
        })
        .map((b) => [a.textContent, b.textContent]),
    ),
  );
  assert.deepEqual(collisions, [], "chart labels need clearance");
  if (lang === "zh") {
    const lines = await page.locator(".deck").evaluate((el) => {
      const node = el.firstChild,
        range = document.createRange(),
        lines = [];
      for (let i = 0; i < node.length; i++) {
        range.setStart(node, i);
        range.setEnd(node, i + 1);
        const y = range.getBoundingClientRect().bottom;
        if (
          !lines.length ||
          Math.abs(lines.at(-1).y - y) > parseFloat(getComputedStyle(el).lineHeight) / 2
        )
          lines.push({ y, text: "" });
        lines.at(-1).text += node.textContent[i];
      }
      return lines.map((l) => l.text.trim());
    });
    assert.ok(
      lines.every((line) => line.length > 2),
      "Chinese deck orphan: " + JSON.stringify(lines),
    );
  }
}
try {
  browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || undefined });
  for (const [width, height] of [
    [1440, 900],
    [1024, 768],
    [375, 812],
  ]) {
    const ctx = await browser.newContext({
      viewport: { width, height },
      permissions: ["clipboard-read", "clipboard-write"],
      reducedMotion: "reduce",
    });
    await ctx.route("**/*", (route) => {
      if (new URL(route.request().url()).origin !== origin) {
        external.push(route.request().url());
        return route.abort();
      }
      return route.continue();
    });
    const page = await ctx.newPage();
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("response", (r) => {
      if (r.status() >= 400) errors.push(r.status() + " " + r.url());
    });
    await page.goto(origin + prefix);
    await page.evaluate(() => document.fonts.ready);
    assert.equal(await page.locator("html").getAttribute("lang"), "en");
    if (shots) await page.screenshot({ path: join(shots, width + "-hero.png") });
    await page.keyboard.press("Tab");
    assert.equal(await page.locator(":focus").getAttribute("href"), "#main");
    assert.ok(
      await page.locator(":focus").evaluate((el) => getComputedStyle(el).outlineStyle !== "none"),
    );
    if (width === 375) {
      await page.locator(".menu").click();
      await page.locator("nav a[href='#trace']").click();
      assert.equal(await page.locator(".menu").getAttribute("aria-expanded"), "false");
    }
    for (const lang of ["en", "zh"]) {
      await page
        .locator(".lang button")
        .nth(lang === "en" ? 0 : 1)
        .click();
      assert.equal(await page.locator("html").getAttribute("lang"), lang === "en" ? "en" : "zh-CN");
      assert.equal(
        await page.locator("#trace h2").innerText(),
        lang === "en" ? "Trace inspector" : "演练轨迹检查器",
      );
      await copyCommands(page, page.locator(".hero"));
      await checkTypography(page, lang);
      if (shots) {
        await page.evaluate(() => scrollTo(0, 0));
        await page.screenshot({ path: join(shots, width + "-hero-" + lang + ".png") });
      }
      const diagram = page.locator(".arch svg:visible");
      assert.equal(await diagram.locator("path:not(defs path):not([marker-end])").count(), 0);
      assert.equal(await diagram.locator(".models-edge[stroke-dasharray][marker-end]").count(), 1);
      assert.ok(await diagram.locator(".publisher-note").isVisible());
      assert.equal(await page.locator(".roadmap li p:visible").count(), 3);
      await page.locator("#issues-tab-2").click();
      await page.locator(".plot-link").click();
      assert.equal(new URL(page.url()).hash, "#trace");
      assert.equal(await page.locator("#issues-tab-0").getAttribute("aria-selected"), "true");
      assert.equal(await page.locator("#stages-tab-2").getAttribute("aria-selected"), "true");
      const prev = page.locator(".trace-nav button").first(),
        next = page.locator(".trace-nav button").last();
      await page.locator("#stages-tab-0").click();
      assert.ok(await prev.isDisabled());
      for (let s = 1; s <= 5; s++) {
        await next.click();
        assert.equal(
          await page.locator("#stages-panel").getAttribute("aria-labelledby"),
          "stages-tab-" + s,
        );
      }
      assert.ok(await next.isDisabled());
      for (let s = 4; s >= 0; s--) {
        await prev.click();
        assert.equal(
          await page.locator("#stages-panel").getAttribute("aria-labelledby"),
          "stages-tab-" + s,
        );
      }
      for (const [q, i] of data.issues.entries()) {
        await page.locator("#issues-tab-" + q).click();
        for (let s = 0; s < 6; s++) {
          await page.locator("#stages-tab-" + s).click();
          const panel = page.locator("#stages-panel");
          assert.equal(await panel.getAttribute("aria-labelledby"), "stages-tab-" + s);
          assert.equal(
            await page.locator("#stages-tab-" + s).getAttribute("aria-selected"),
            "true",
          );
          const expected = [
            i.quote,
            i.run.protocol_hash,
            i.run.evidence,
            i.block + " · critiques.json",
            "version_sync_linter",
            i.dry.content_hash,
          ][s];
          assert.ok((await panel.textContent()).includes(expected), expected);
          if (s === 2) {
            assert.equal(await panel.locator("tbody tr").count(), i.arms.length);
            await panel.locator("summary").click();
            assert.deepEqual(JSON.parse(await panel.locator("details pre").textContent()), i.run);
            await panel.locator("summary").click();
          }
          if (s === 3)
            for (const v of [0, 1]) {
              await page.locator("#versions-tab-" + v).click();
              assert.equal(await panel.locator(".diff p").textContent(), i.excerpts[v]);
              assert.ok((await panel.textContent()).includes(i.critiques[v].feedback));
            }
          if (s === 5) {
            await panel.locator("summary").click();
            assert.deepEqual(
              JSON.parse(await panel.locator("details pre").textContent()),
              i.dry.payload,
            );
            await copyCommands(page, panel);
          }
          await layout(page, [width, lang, q, s].join("/"));
          traceStates++;
        }
      }
      for (const [f, signal] of [
        "approval_blocked",
        "rejected_by_guard",
        "env_scrubbed",
      ].entries()) {
        await page.locator("#faults-tab-" + f).click();
        const d = JSON.parse(await page.locator(".diagnostic pre").textContent());
        assert.equal((f === 2 ? d.result : d.error).code, signal);
        assert.equal(d.exit_code, f === 2 ? 0 : 5);
        assert.ok(d.action && d.outcome);
        if (shots && f === 1)
          await page
            .locator("#faults-panel")
            .screenshot({ path: join(shots, width + "-fault-" + lang + ".png") });
        await layout(page, "fault " + f);
      }
      for (let m = 0; m < 3; m++) {
        await page.locator("#modes-tab-" + m).click();
        await copyCommands(page, page.locator("#modes-panel"));
        const right = await page
          .locator("#modes-panel .command")
          .evaluateAll((nodes) => nodes.map((el) => el.getBoundingClientRect().right));
        assert.ok(Math.max(...right) - Math.min(...right) <= 1, "command blocks should align");
        await layout(page, "mode " + m);
      }
      for (const [id, key] of [
        ["issues", "ArrowRight"],
        ["stages", "ArrowDown"],
        ["modes", "ArrowRight"],
      ]) {
        await page.locator("#" + id + "-tab-0").focus();
        await page.keyboard.press(key);
        assert.equal(await page.locator(":focus").getAttribute("id"), id + "-tab-1");
        assert.equal(await page.locator(":focus").getAttribute("aria-selected"), "true");
        assert.ok(
          await page
            .locator(":focus")
            .evaluate(
              (el) => el.matches(":focus-visible") && getComputedStyle(el).outlineWidth === "3px",
            ),
        );
      }
    }
    if (shots) {
      await page.locator("#stages-tab-2").click();
      await page.locator("#trace").scrollIntoViewIfNeeded();
      await page.locator("#trace").screenshot({ path: join(shots, width + "-trace-zh.png") });
    }
    await ctx.close();
    console.log(
      width +
        "px: both languages, all trace, guardrail, quickstart, clipboard, keyboard and overflow checks passed",
    );
  }
  assert.deepEqual(errors, []);
  assert.deepEqual(external, []);
  console.log(
    traceStates +
      " trace states; " +
      copies +
      " clipboard comparisons; 0 console/runtime/HTTP errors; 0 external requests.",
  );
} finally {
  await browser?.close();
  await new Promise((resolve) => server.close(resolve));
}
