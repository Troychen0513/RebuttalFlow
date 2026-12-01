# Local Workflow Studio

## Inspect an existing paper

Run `rebuttal ui --project-dir /path/to/paper --port 8766` in your trusted
terminal. Open the printed loopback URL. This mode ships in the Python wheel,
requires no npm installation and never asks for an OpenReview login.
The alternate repository entry point is
`python website/bridge/server.py --project-dir /path/to/paper`.
The Board, Impact & Evidence, and Review & Submit tabs read the same persistent
workspace as the CLI. The browser can confirm version-pinned Gate 1/2 decisions,
audit, preview and export locally. It cannot create a publication ticket or post.
Closing the server does not remove the workspace. Use Ctrl-C to stop serving.

## Temporary private review sessions

From the repository root in the trusted project virtual environment:

```sh
python -m pip install -e '.[openreview]'
npm --prefix website install
npm --prefix website run build
python website/bridge/server.py
# Or, with Claude Code credentials configured in this terminal:
python website/bridge/server.py --agent claude
```

Open **http://127.0.0.1:8765/#local** for Local Live. This exact origin serves
the built Studio and the API. Static deployments never probe loopback, receive
real login fields in Live mode, or need a backend. No tunnel, reverse proxy,
public binding, wildcard CORS, or remote web origin is supported.

The bridge creates a new private workspace per session under the system temp
directory. Set `--workspace-parent /path/outside/git` to retain sessions
elsewhere. Session handles are random and held in memory. Stopping the bridge
invalidates those handles, **not** the local research files. Keep the machine
and workspace private. Like the CLI, this does not protect against a malicious
process already running as the same OS user.

The login goes to the fixed official OpenReview HTTPS endpoint via a read-only
session; no redirects, environment proxies, SDK login prompts or stored login.
Only author-visible reviews can be retrieved. Interactive MFA/challenges stop
the sync; use the personal terminal CLI. Request logging is disabled. Python
and JavaScript cannot guarantee physical zeroization of immutable strings.
Private review snapshots **are intentionally archived**, unlike login inputs.

After sync, inspect the selected agent, exact narrative fields and dispatch ceiling
before authorizing their disclosure. The bridge defaults to Codex; `--agent claude`
uses the [Claude Code CLI and credentials](../../docs/cli-guide.md#respond-to-an-author-visible-openreview-forum)
from the terminal, never from the browser. Each session pins the selected agent.
Each mutation requires the current session revision; human
consent cannot be reused for different material. The private author path is
design-only: no GPU runs, simulated scores, or manuscript edits. Review issues,
designs, Critic results, venue routes, and each exact sealed payload. Missing
routes, failed audits, and unresolved critiques stop progress; inspect the
private workspace with the core CLI. No browser action can publish.

Only health, session creation, read-only sync, allowlisted step actions and
SSE are served. SSE projects state-transition metadata from the actual ledger;
private payloads are not broadcast. No user-supplied shell commands or paths.
Run `.venv/bin/pytest -q website/bridge/test_bridge.py` for mocked offline acceptance.
