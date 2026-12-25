import { formatSeconds } from "./format";
import type { RunDetail } from "./types";

/** What the guardian is doing right now, for a run that is still going. */
export function describeProgress(run: RunDetail): string {
  const last = run.windows.at(-1);
  if (!last) return "Starting v1, v2 and the router.";
  if (!run.baseline) return "Learning what normal looks like from v1.";
  const cfg = run.config;
  switch (last.state_after) {
    case "suspect":
      return `A window breached. Watching: ${cfg.breach_windows} in a row, or ${cfg.flap_breaches} of the last ${cfg.flap_span}, roll it back.`;
    case "rollback":
    case "verifying":
      return `Traffic is back on v1. Waiting for ${cfg.verify_windows} healthy windows in a row before calling it recovered.`;
    case "resolved":
      return "Recovery was verified. The run goes on to its last window.";
    case "unresolved":
      return "Recovery was not verified in time, so this needs a person. The run goes on to its last window.";
    default:
      return last.version === "v1" ? "v1 is serving and healthy. v2 is released next." : `${last.version} is serving and healthy.`;
  }
}

/** One plain-language summary of how a run ended. Never claims a recovery that was not verified. */
export function describeRun(run: RunDetail): string {
  if (run.status === "running") return describeProgress(run);
  const kept = run.windows.length === 0 ? "It stopped before the first window." : `The ${run.windows.length} windows before that are kept.`;
  if (run.status === "interrupted") return `The backend stopped while this run was going, so there is no result. ${kept}`;
  if (run.status === "failed") return `The live run broke down, so there is no result. ${kept} ${run.error ?? ""}`.trim();
  const s = run.summary;
  const fault = s.fault_start_s === null ? "" : `The fault began at ${formatSeconds(s.fault_start_s)} (ground truth, known only to the simulator). `;
  if (s.outcome === "resolved")
    return `${fault}The breach was confirmed after ${formatSeconds(s.detection_delay_s)}, traffic went back to v1, and recovery was verified ${formatSeconds(s.time_to_recovery_s)} later.`;
  if (s.outcome === "unresolved" && !run.incidents.some((i) => i.outcome === "unresolved" && i.rolled_back))
    return `${fault}v1 was already serving when the breach was sustained, so there was nothing safer to switch to. This incident needs a person. It is not reported as fixed.`;
  if (s.outcome === "unresolved")
    return `${fault}Traffic went back to v1, but recovery was not verified in time, so this incident needs a person. It is not reported as fixed.`;
  if (s.outcome === "dismissed") return `${fault}A bad window appeared, then cleared by itself before the breach was sustained. No rollback was needed.`;
  if (s.outcome === "open" && s.rolled_back)
    return `${fault}Traffic went back to v1, but the run ended before recovery was verified. It is not reported as fixed.`;
  if (s.outcome === "open") return `${fault}The run ended while the guardian was still watching a breach, so there is no result yet.`;
  return "Nothing breached for long enough to matter, so the guardian took no action.";
}
