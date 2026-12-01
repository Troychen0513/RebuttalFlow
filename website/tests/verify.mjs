// Run after npm run build. Set BROWSER_CHANNEL=chrome to use installed Chrome.
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { readFile, mkdir } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";
import { verifyInspector } from "./inspector.mjs";

const root = fileURLToPath(new URL("../dist/", import.meta.url));
const data = JSON.parse(await readFile(new URL("../src/data/fixture.json", import.meta.url)));
const readme = await readFile(new URL("../../README.md", import.meta.url), "utf8");
const citation = readme.match(/```bibtex\n([\s\S]*?)\n```/)[1];
const prefix = "/RebuttalFlow/";
const mime = {
  html: "text/html",
  js: "application/javascript",
  css: "text/css",
  svg: "image/svg+xml",
  png: "image/png",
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
  playthroughs = 0,
  copies = 0;
const shots = process.env.SCREENSHOT_DIR;
const credentials = '.launch input:is([type="email"], [type="password"])';
function monitor(ctx) {
  ctx.on("page", p => {
    p.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
    p.on("pageerror", e => errors.push(e.message));
    p.on("response", r => { if (r.status() >= 400) errors.push(r.status() + " " + r.url()); });
  });
}
if (shots) await mkdir(shots, { recursive: true });
async function layout(p) {
  const overflow = await p.evaluate(() => document.documentElement.scrollWidth > innerWidth);
  assert.equal(overflow, false, "horizontal overflow");
  for (const el of await p
    .locator(".tile:visible strong,.tile:visible small,.phase-heading:visible,.workspace-head h2:visible")
    .all()) {
    assert.ok(
      await el.evaluate(
        (e) => e.scrollWidth <= e.clientWidth + 1 || getComputedStyle(e).display === "inline",
      ),
      "node label clipped",
    );
  }
}
async function phase(p, name) {
  await p.waitForFunction(
    (n) => document.querySelector(".status-line code")?.textContent === n,
    name,
    { timeout: 12500 },
  );
}
async function consent(p) {
  await phase(p, "gate1");
  const checks = p.locator(".checkrow input");
  assert.equal(await checks.count(), 3);
  assert.ok(await p.locator(".inspector .primary").isDisabled());
  for (const c of await checks.all()) await c.check();
  await p.locator(".inspector .primary").click();
}
async function projectPage(p, width, lang) {
  await p.locator("header .brand").click();
  const project = p.locator(".project-page");
  assert.equal(await project.locator("h1").innerText(), "RebuttalFlow");
  assert.equal(await p.locator("#playground").isVisible(), false);
  const figure = project.locator("#architecture img");
  await figure.evaluate(img => img.decode());
  assert.ok(await figure.evaluate(img => img.naturalWidth >= 1600));
  assert.equal(await figure.locator("..").getAttribute("href"), await figure.getAttribute("src"));
  assert.equal(await project.locator("#example").count(), 0);
  assert.doesNotMatch(await project.innerText(), /82\.3%|Noise2Same|\bC[123]\b|BSD68|SIDD|22\.26|27\.95/);
  const showcase = project.locator("#showcase");
  assert.match(await showcase.innerText(), /gpt-6\.1-sol[\s\S]*R1-Q01[\s\S]*E001/);
  assert.match(await showcase.locator("table").innerText(), /5\.08%[\s\S]*10\.58%[\s\S]*22\.08%[\s\S]*18\.83%/);
  // The actual response belongs in the exported figure, not in a collapsed transcript below it.
  const flow = showcase.locator(".research-showcase .case-flow");
  const reply = flow.getByRole("tabpanel");
  assert.ok(await reply.isVisible());
  assert.match(await reply.innerText(), /E001; C001/);
  assert.match(await reply.innerText(), /statistical significance|统计显著性/);
  for (const [index, citation] of [[1, "E002; C002"], [2, "0.891667"], [3, "0.62"]]) {
    const tab = flow.getByRole("tab").nth(index);
    if (index === 2) await flow.getByRole("tab").nth(1).press("ArrowRight");
    else await tab.click();
    assert.equal(await tab.getAttribute("aria-selected"), "true");
    assert.ok((await reply.innerText()).includes(citation));
  }
  await flow.getByRole("tab").last().press("Home");
  for (const band of await flow.locator(":scope > .zone").all()) {
    const gap = await band.evaluate(el => el.getBoundingClientRect().bottom -
      Math.max(...Array.from(el.children, child => child.getBoundingClientRect().bottom)));
    assert.ok(gap >= 0 && gap < 12, `Unused space below showcase band: ${gap}px`);
  }
  const caseLink = p.locator('a[href="#evidence-audit"]');
  assert.equal(await caseLink.count(), 1);
  if (!(await caseLink.isVisible())) await p.locator(".menu").click();
  await caseLink.click();
  await p.locator("#audit-heading").waitFor();
  assert.match(await p.locator("#evidence-audit [role=tabpanel]").innerText(), /BSD68/);
  await p.goBack();
  await project.waitFor();
  await project.locator(".package-map summary").click();
  assert.equal(await project.locator(".arch svg:visible").count(), 1);
  await project.locator(".package-map summary").click();
  const cite = project.locator("#cite");
  assert.equal(await cite.locator("code").textContent(), citation);
  await cite.getByRole("button").click();
  assert.equal(await p.evaluate(() => navigator.clipboard.readText()), await cite.locator("code").textContent());
  await layout(p);
  await p.evaluate(() => scrollTo(0, 0));
  if (shots) {
    await p.screenshot({ path: join(shots, width + "-" + lang + "-project.png") });
    await p.screenshot({ path: join(shots, width + "-" + lang + "-full.png"), fullPage: true });
  }
  await project.locator('.hero-resources a[href="#studio"]').click();
  await p.locator(".workspace").waitFor();
}
async function evidenceCase(p, lang, width) {
  await p.evaluate(() => scrollTo(0, 0));
  const section = p.locator("#evidence-audit");
  assert.equal(await section.count(), 0);
  assert.doesNotMatch(await p.locator("main").innerText(), /Noise2Same/);
  const quickstartLink = p.locator('.intro a[href="#quickstart"]');
  const box = await quickstartLink.boundingBox();
  assert.ok(box && box.y >= 0 && box.y + box.height <= p.viewportSize().height);
  const forum = p.locator('input[type="url"]');
  await p.locator(".input-line button").click();
  const demoForum = await forum.inputValue();
  const navigation = p.locator('#navigation a[href="#evidence-audit"]');
  const menu = p.locator(".menu");
  if (await menu.isVisible()) {
    await menu.click();
    await layout(p);
  }
  await navigation.click();
  await section.waitFor();
  assert.match(p.url(), /#evidence-audit$/);
  assert.equal(await navigation.getAttribute("aria-current"), "page");
  assert.equal(await p.locator("h1:visible").innerText(), "Noise2Same");
  assert.equal(await p.locator("#playground").isVisible(), false);
  assert.equal(await section.locator("input").count(), 0);
  const tabs = section.getByRole("tab");
  assert.equal(await tabs.count(), 3);
  const panel = section.getByRole("tabpanel");
  assert.equal(await tabs.nth(1).getAttribute("aria-selected"), "true");
  const counterexample = panel.locator("tr[data-verdict=contradicted]");
  assert.match(await counterexample.innerText(), /BSD68[\s\S]*27\.95[\s\S]*28\.20/);
  assert.equal(await panel.locator("tbody tr").count(), 6);
  await tabs.nth(1).press("Home");
  assert.equal(await tabs.first().getAttribute("aria-selected"), "true");
  assert.match(await panel.locator("tbody").innerText(), /ImageNet[\s\S]*22\.26[\s\S]*8\.62/);
  await tabs.first().press("End");
  assert.equal(await tabs.last().getAttribute("aria-selected"), "true");
  assert.match(await panel.locator("tbody").innerText(), /SIDD/);
  assert.match(await panel.innerText(), lang === "en" ? /Not in the imported table/ : /导入表格未包含/);
  const command = section.locator(".command");
  await command.locator("button").click();
  assert.equal(await p.evaluate(() => navigator.clipboard.readText()), await command.locator("code").textContent());
  assert.match(await command.locator("code").textContent(), /rebuttal draft evidence-audit/);
  assert.match(await section.locator('a[href*="-Paper.pdf"]').getAttribute("href"), /#page=8$/);
  assert.equal(await section.locator('a[href*="-Review.html"]').count(), 1);
  await tabs.nth(1).click();
  await layout(p);
  if (shots) await section.screenshot({ path: join(shots, width + "-" + lang + "-audit.png") });
  await p.goBack();
  await forum.waitFor();
  assert.equal(await section.count(), 0);
  assert.equal(await forum.inputValue(), demoForum);
  await p.goForward();
  await section.waitFor();
  await section.locator('a[href="#playground"]').click();
  await forum.waitFor();
  assert.match(p.url(), /#playground$/);
  assert.equal(await forum.inputValue(), demoForum);
  await p.locator(".reset").click();
}
async function directCase(ctx) {
  const p = await ctx.newPage();
  try {
    await p.goto(origin + prefix + "#evidence-audit");
    await p.reload();
    await p.locator("#audit-heading").waitFor();
    assert.equal(await p.locator("#playground").count(), 0);
    assert.match(await p.title(), /Noise2Same/);
    await p.locator(".skip").focus();
    await p.keyboard.press("Enter");
    assert.match(p.url(), /#evidence-audit$/);
    assert.equal(await p.locator(":focus").getAttribute("id"), "evidence-audit");
    const menu = p.locator(".menu");
    if (await menu.isVisible()) await menu.click();
    await p.locator('#navigation a[href="#quickstart"]').click();
    await p.locator("#quickstart").waitFor();
    const section = await p.locator("#quickstart").boundingBox();
    assert.ok(section && section.y >= 0 && section.y < p.viewportSize().height);
    assert.equal(await p.locator("#evidence-audit").count(), 0);
  } finally {
    await p.close();
  }
}
async function localConsent(agent, width) {
  const liveOrigin = "http://127.0.0.1:8765";
  const session = "/api/sessions/mock-session";
  const view = {
    agent,
    workspace: "/private/fixture",
    node: 1,
    next: "triage",
    revision: "review-1",
    material: { reviews: { R1: ["Fixture review only."] }, max_worker_dispatches: 5 },
  };
  const ctx = await browser.newContext({ viewport: { width, height: 900 } });
  monitor(ctx);
  let steps = 0;
  try {
    await ctx.route("**/*", async (r) => {
      const url = new URL(r.request().url());
      if (url.origin !== liveOrigin) {
        external.push(url.href);
        return r.abort();
      }
      const path = url.pathname;
      if (path === "/api/health") return r.fulfill({ json: { ok: true, mode: "local_bridge" } });
      if (path === "/api/sessions")
        return r.fulfill({ json: { ...view, node: 0, next: "sync", session_id: "mock-session" } });
      if (path === session + "/sync") {
        assert.deepEqual(r.request().postDataJSON(), {
          forum_url: "https://openreview.net/forum?id=FixtureOnly",
          email: "fixture@example.invalid",
          password: "fixture",
        });
        return r.fulfill({ json: view });
      }
      if (path === session + "/events")
        return r.fulfill({ contentType: "text/event-stream", body: ": fixture\n\n" });
      if (path === session + "/step") {
        steps++;
        assert.deepEqual(r.request().postDataJSON(), {
          action: "triage",
          revision: view.revision,
          confirm: true,
          issues: [],
        });
        return r.fulfill({ json: { ...view, next: "confirm_issues", node: 2, revision: "review-2" } });
      }
      const file = path === "/" ? "index.html" : path.slice(1);
      return r.fulfill({
        path: join(root, file),
        contentType: mime[file.split(".").pop()] || "application/octet-stream",
      });
    });
    const p = await ctx.newPage();
    await p.goto(liveOrigin + "/#local");
    const local = p.getByRole("button", { name: "Local Live" });
    const sandbox = p.getByRole("button", { name: "Sandbox Demo" });
    const email = p.locator('input[type="email"]');
    const password = p.locator('input[type="password"]');
    await password.waitFor();
    assert.equal(await local.getAttribute("aria-pressed"), "true");
    await email.fill("discard@example.invalid");
    await password.fill("discard-me");
    await p.locator("header .brand").click();
    await p.locator(".project-page").waitFor();
    assert.equal(await p.locator(credentials).count(), 0);
    await p.locator('.hero-resources a[href="#studio"]').click();
    await password.waitFor();
    assert.equal(await email.inputValue(), "");
    assert.equal(await password.inputValue(), "");
    await password.fill("discard-me");
    await sandbox.click();
    assert.equal(await p.locator(credentials).count(), 0);
    await local.click();
    assert.equal(await email.inputValue(), "");
    assert.equal(await password.inputValue(), "");
    await p.locator('input[type="url"]').fill("https://openreview.net/forum?id=FixtureOnly");
    await email.fill("fixture@example.invalid");
    await password.fill("fixture");
    await p.locator(".launch .primary").click();
    const approve = p.getByRole("button", { name: `Authorize ${agent} triage` });
    await approve.waitFor();
    assert.equal(await email.inputValue(), "");
    assert.equal(await password.inputValue(), "");
    assert.ok(await approve.isDisabled());
    assert.match(await p.locator(".inspector .warn").innerText(), new RegExp(agent));
    assert.equal(steps, 0);
    await p.locator(".lang button").last().click();
    await p.getByRole("button", { name: `授权 ${agent} 分流` }).waitFor();
    await layout(p);
    await p.locator(".inspector .checkrow input").check();
    await p.getByRole("button", { name: `授权 ${agent} 分流` }).click();
    await phase(p, "confirm_issues");
    assert.equal(steps, 1);
  } finally {
    await ctx.close();
  }
}
try {
  browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || undefined });
  await verifyInspector(browser, shots);
  for (const [w, h] of [
    [1440, 900],
    [1024, 768],
    [375, 812],
  ]) {
    const ctx = await browser.newContext({
      viewport: { width: w, height: h },
      permissions: ["clipboard-read", "clipboard-write"],
      reducedMotion: "reduce",
    });
    await ctx.route("**/*", (r) => {
      if (new URL(r.request().url()).origin !== origin) {
        external.push(r.request().url());
        return r.abort();
      }
      return r.continue();
    });
    monitor(ctx);
    const p = await ctx.newPage();
    await p.goto(origin + prefix);
    assert.equal(await p.locator("h1").innerText(), "RebuttalFlow");
    assert.equal(await p.locator("#playground").count(), 0);
    await p.evaluate(() => document.fonts.ready);
    await p.keyboard.press("Tab");
    assert.equal(await p.locator(":focus").getAttribute("href"), "#main");
    for (const [li, lang] of ["en", "zh-CN"].entries()) {
      await p.locator(".lang button").nth(li).click();
      assert.equal(await p.locator("html").getAttribute("lang"), lang);
      assert.equal(await p.locator(credentials).count(), 0);
      await projectPage(p, w, lang);
      await layout(p);
      const tiles = p.locator(".tile:visible");
      assert.equal(await tiles.count(), 8);
      const stageLabels = p.locator(w === 375 ? ".mobile-stage .phase-heading" : ".phase-frame .phase-heading");
      assert.equal(await stageLabels.count(), 3);
      await tiles.nth(1).click();
      assert.equal(await p.locator(".route-map li").count(), 3);
      if (shots) {
        await p.evaluate(() => scrollTo(0, 0));
        await p.screenshot({ path: join(shots, w + "-" + lang + ".png") });
      }
      await evidenceCase(p, lang, w);
      await p.locator(".modes button").last().click();
      assert.ok(await p.locator(".bridge-hint").isVisible());
      assert.equal(await p.locator(credentials).count(), 0);
      await p.locator(".modes button").last().click();
      for (let n = 0; n < 8; n++) {
        await tiles.nth(n).click();
        assert.equal(await tiles.nth(n).getAttribute("aria-pressed"), "true");
        await layout(p);
      }
      await tiles.nth(4).click();
      for (const [j, item] of data.issues.entries()) {
        await p.locator(".issue-select select").selectOption(String(j));
        assert.ok((await p.locator(".bars").textContent()).includes(item.conditions[0]));
      }
      await tiles.nth(5).click();
      await p.locator(".issue-select select").selectOption("0");
      for (const v of [0, 1]) {
        await p.locator(".inspector .seg button").nth(v).click();
        assert.ok(
          (await p.locator(".inspector pre").textContent()).includes(
            data.issues[0].critiques[v].feedback,
          ),
        );
      }
      if (w !== 375) {
        assert.equal(await p.locator(".react-flow__edge-path").count(), 8);
        await p.locator(".zoom button").first().click();
        await p.locator(".zoom button").last().click();
      }
      await p.locator(".input-line button").click();
      assert.match(await p.locator('input[type="url"]').inputValue(), /OFFLINE-DEMO/);
      assert.equal(await p.locator(credentials).count(), 0);
      await p.locator(".launch .primary").click();
      await phase(p, "gate1");
      const first = p.locator(".checkrow input").first();
      await first.check();
      await p.locator("header .brand").click();
      await p.locator('.hero-resources a[href="#studio"]').click();
      assert.ok(await first.isChecked());
      await p
        .locator(".lang button")
        .nth(1 - li)
        .click();
      assert.ok(await first.isChecked());
      await phase(p, "gate1");
      await p.locator(".lang button").nth(li).click();
      await first.uncheck();
      await consent(p);
      await phase(p, "gate2");
      const log = await p.locator(".console-lines").innerText();
      for (const verdict of ["author_v1", "revise", "author_v2", "accept"])
        assert.ok(log.includes(verdict));
      await p.locator(".inspector .minor").click();
      await phase(p, "tampered");
      const changed = await p.locator(".danger .hash").textContent();
      assert.notEqual(changed, data.issues[0].dry.content_hash);
      await p.locator(".inspector .primary").click();
      await phase(p, "done");
      assert.deepEqual(
        JSON.parse(await p.locator(".inspector pre").textContent()),
        data.issues[0].dry,
      );
      playthroughs++;
      await p.locator(".reset").click();
      await phase(p, "idle");
      await p.locator('.intro a[href="#quickstart"]').click();
      await p.locator("#quickstart").waitFor();
      assert.equal(await p.locator("#quickstart [role=tab]").count(), 4);
      for (let m = 0; m < 4; m++) {
        await p.locator("#modes-tab-" + m).click();
        const cmd = p.locator("#modes-panel .command");
        await cmd.locator("button").click();
        assert.equal(
          await p.evaluate(() => navigator.clipboard.readText()),
          await cmd.locator("code").textContent(),
        );
        copies++;
        await layout(p);
      }
    }
    await directCase(ctx);
    if (w === 1440) {
      await p.locator('.hero-resources a[href="#studio"]').click();
      for (const width of [820, 375, 1024, w]) {
        await p.setViewportSize({ width, height: h });
        if (width === 375) {
          await p.locator(".mobile-flow").waitFor();
        } else {
          await p.waitForFunction(() => {
            const area = document.querySelector(".desktop-flow").getBoundingClientRect();
            return area.width && [...document.querySelectorAll(".phase-frame")].every(el => {
              const frame = el.getBoundingClientRect();
              return frame.width && frame.left >= area.left - 1 && frame.right <= area.right + 1
                && frame.top >= area.top - 1 && frame.bottom <= area.bottom + 1;
            });
          });
        }
      }
      for (const fault of ["FI-07", "FI-09", "FI-10"]) {
        await p.locator(".fault-select select").selectOption(fault);
        await p.locator(".launch .primary").click();
        await consent(p);
        if (fault === "FI-07") {
          await phase(p, "blocked");
          assert.ok((await p.locator(".console-lines").innerText()).includes("needs_human_review"));
        } else {
          await phase(p, "gate2");
          await p.locator(".inspector .primary").click();
          if (fault === "FI-09") {
            await phase(p, "tampered");
            await p.locator(".inspector .primary").click();
          }
          await phase(p, "done");
          if (fault === "FI-10")
            assert.ok((await p.locator(".console-lines").innerText()).includes("env_scrubbed"));
        }
        await p.locator(".reset").click();
      }
    }
    await ctx.close();
    console.log(w + "px: EN + 中文 passed (playthrough, evidence case, gates, commands, layout)");
  }
  await localConsent("Codex", 1440);
  await localConsent("Claude Code", 375);
  assert.deepEqual(errors, []);
  assert.deepEqual(external, []);
  assert.equal(copies, 24);
  console.log(
    playthroughs +
      " full playthroughs; 3 fault modes; " +
      copies +
      " Quickstart clipboard checks; project, citation and public audit checks; mock Codex and Claude Code consent checks; 0 console/runtime/HTTP errors; 0 external requests.",
  );
} finally {
  await browser?.close();
  await new Promise((resolve) => server.close(resolve));
}
