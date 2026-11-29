import fixture from "./fixture.json";

// Captured by scripts/export_trace.py from the offline demo, never fetched at runtime.
export const { issues, audit, issueCount, runCount, observations, published } = fixture;
export type TraceIssue = (typeof issues)[number];
export const disclaimer = "simulated observations, not paper results";
