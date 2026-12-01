# RebuttalFlow showcase

> 历史展示站（v0.1/v0.2）：下文旧版流程不属于 v0.3 运行契约。当前本机工作台请运行 `rebuttal ui`；旧版真实工作流桥接器已移除。

A bilingual (English / 中文) research project page, interactive Studio and public evidence audit.
The root introduces the framework, its three stages, file-first workspace, quickstart and citation.
The R1-Q01 revision trace belongs in the [Studio](https://zhoujun-ye.github.io/RebuttalFlow/#studio),
not on the project page. The legacy `#playground` URL still works.
The Studio's default Sandbox replays the fixture
in the browser with two human gates, an Author/Critic loop, and three simulated
faults. It needs no backend, external fonts, model calls or OpenReview account.
Signing checks the reviewed text with Web Crypto SHA-256 (use HTTPS or loopback).
The [Case study view](https://zhoujun-ye.github.io/RebuttalFlow/#evidence-audit)
is separate from the Studio. It uses the [public evidence audit](../examples/public_evidence_audit/README.md)
to check an illustrative draft, not the authors' reply. It bundles a report
snapshot and does not accept private files.
The optional [Local Live bridge](bridge/README.md) serves its own same-origin
Studio for read-only author login, consent-bound Codex or Claude Code handoffs and dry-run only.
Copying a command never executes it.

The interactive canvas and framework section share the paper figure's stage colors
and illustrations. The full-size PNG comes from `docs/assets/`; only the small
SVG symbols ship with the canvas. After revising the editable drawing, refresh
those symbols with `python3 website/scripts/export_workflow_icons.py` from the
repository root.

From this directory:

```sh
npm install
npm run dev
npm run typecheck
npm run build
```

`dist/` can be served at the root or a subpath. To check the built site with
Playwright, run `npx playwright install chromium` once, then `npm run test:ui`.
Alternatively, use `BROWSER_CHANNEL=chrome npm run test:ui` with installed
Google Chrome. The test starts and stops its own subpath server, rejects external
requests, and exercises both languages at 1440, 1024, and 375 px. Set
`SCREENSHOT_DIR` to retain screenshots outside the checkout.

## GitHub Pages

The [project page](https://zhoujun-ye.github.io/RebuttalFlow/) is served from
the root of the `gh-pages` branch. After pushing the source to `main`, run
`npm ci` and `npm run deploy:pages` here to typecheck, rebuild and publish that
revision. Only the generated HTML, icon, fonts and compiled assets are deployed.
The Python bridge runs on the visitor's machine, not on Pages.

## Trace provenance

`src/data/fixture.json` is a build-time snapshot of three issue paths from one
completed public, fictional offline demo. It contains the actual dry-run payloads,
not reusable approvals. To refresh, from the **repository root**:

```sh
DEMO="$(mktemp -d)"
.venv/bin/python examples/rebuttal_demo/run.py --output "$DEMO"
.venv/bin/python website/scripts/export_trace.py "$DEMO"
```

The exporter checks final replies and Critic reports against the checked-in
references, checks source hashes, and derives the tables from measured per-seed
rows, not the generator targets in `designs.yaml`. Run IDs and fixture ticket IDs
will change on replay. The guardrail panel is separately based on FI-07/09/10;
it describes the tests, not incidents in this successful trace.

`src/data/audit-case.json` is the JSON output of the
[public evidence-audit case](../examples/public_evidence_audit/README.md) with
global `--json`. Exit `4` is expected for the sample draft. The Python
integration test compares the bundled snapshot with a fresh CLI report.
