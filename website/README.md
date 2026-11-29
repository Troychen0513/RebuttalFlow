# RebuttalFlow showcase

A bilingual, static walkthrough, not a control plane. No account, backend,
analytics, external fonts, model calls, or OpenReview connection. Copying a
command never executes it. GitHub links are ordinary outbound navigation.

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
