import { formatSeconds } from "./format";
import type { RunDetail } from "./types";

/** One plain-language summary of how a run ended. Never claims a recovery that was not verified. */
export function describeRun(run: RunDetail): string {
  const s = run.summary;
  const fault = s.fault_start_s === null ? "" : `The fault began at ${formatSeconds(s.fault_start_s)} (ground truth, known only to the simulator). `;
  if (s.outcome === "resolved")
    return `${fault}The breach was confirmed after ${formatSeconds(s.detection_delay_s)}, traffic went back to v1, and recovery was verified ${formatSeconds(s.time_to_recovery_s)} later.`;
  if (s.outcome === "unresolved")
    return `${fault}Traffic went back to v1, but recovery was not verified in time, so this incident needs a person. It is not reported as fixed.`;
  if (s.outcome === "dismissed") return `${fault}A bad window appeared, then cleared by itself before the breach was sustained. No rollback was needed.`;
  return "Nothing breached for long enough to matter, so the guardian took no action.";
}
