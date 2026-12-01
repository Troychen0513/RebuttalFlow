# What the offline rehearsal measured

One synthetic paper, three reviewers, six quote-bound concerns. The same scripted author and decisions were replayed once per interface in separate new directories on macOS, with dependencies already installed. The MCP path used a real stdio subprocess. These are integration measurements, **not** model trials or human onboarding measurements.

| Outcome | CLI | MCP + human CLI gates |
| --- | ---: | ---: |
| Fixture setup (seconds; included below) | 0.57 | 0.51 |
| End-to-end scripted wall time (seconds) | 8.60 | 5.01 |
| Injected changes / interruptions exercised | 5/5 | 5/5 |
| Explicitly linked concerns covered at final audit | 6/6 | 6/6 |
| Strict export after only R1 repaired | blocked, exit 4 | blocked, exit 4 |
| Strict export after all affected replies repaired | 3 files | 3 files |
| Model calls / live posts | 0 / 0 | 0 / 0 |

The two strict exports were byte-identical. The letters contained 92, 168 and 68 characters for R1, R2 and R3 respectively. The original mapped counterexample and superseded strategy remained inspectable. An omitted large-scale experiment was disclosed, not counted as a successful experiment. A single run per interface is not a speed comparison. To repeat it, follow the [rehearsal](../lightweight_workspace_demo/); each output directory includes its own `rehearsal.json` and event history.

**Model and human results:** A (plain prompt), B (strong skill), and C (MCP + thin skill) are all unmeasured. Preparing the matched study and running `report` before collecting data yields null for all three rates, setup and elapsed time, syncs, budgets and tokens. No expert graded claim traceability or scientific honesty here; a passing deterministic audit does not measure either. The five-minute onboarding and 30-second inspection targets need first-time participants. Use the [protocol](README.md) and [report template](report-template.md) for those separate measurements.
