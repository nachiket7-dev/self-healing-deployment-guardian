import { formatMs, formatPercent, formatSeconds } from "./format";
import type { RunDetail, WindowRow } from "./types";

/** What one window meant to the guardian. */
function meaning(w: WindowRow): string {
  if (!w.judged) return "The guardian was still learning what normal looks like.";
  if (w.action === "rollback") return "The breach is sustained, so the router switches back to v1.";
  if (w.state_after === "unresolved") return "Recovery is not verified, so this needs a person.";
  if (w.verdict === "no_data") return "That is too few to judge.";
  const breach = w.verdict === "breach";
  if (w.state_after === "verifying") {
    if (breach) return "It breached a limit, so it does not count towards recovery.";
    if (w.version === "v2") return "These were already on their way to v2, so it does not count towards recovery.";
    return "It counts towards verifying the recovery.";
  }
  if (breach) return "It breached a limit, and the guardian is watching.";
  if (w.state_after === "resolved") return w.state_before === "resolved" ? "Within the limits, after recovery was verified." : "Now the recovery was verified.";
  if (w.state_after === "suspect") return "Within the limits, but the guardian is still watching.";
  return w.state_before === "suspect" ? "Back to healthy, and no rollback was needed." : "Within the limits.";
}

/** One window in words: where the traffic went, how that version did, and what it meant. The text for the traffic diagram. */
export function describeWindow(w: WindowRow | undefined): string {
  if (!w) return "Waiting for the first window.";
  const measured = w.requests > 0 ? `${w.requests} requests went to ${w.version}, p95 ${formatMs(w.p95_ms).replace(" ", "\u00a0")}, error rate ${formatPercent(w.error_rate, 1)}` : `no requests were answered by ${w.version}`;
  return `Window ${w.idx}: ${measured}. ${meaning(w)}`;
}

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

/** Window numbers in words: 8 to 10, 12 and 15. */
export function spans(windows: number[]): string {
  const runs: number[][] = [];
  for (const w of windows) {
    const run = runs.at(-1);
    if (run && w === run[run.length - 1] + 1) run.push(w);
    else runs.push([w]);
  }
  const parts = runs.map((r) => (r.length === 1 ? `${r[0]}` : `${r[0]} to ${r[r.length - 1]}`));
  return parts.length < 2 ? (parts[0] ?? "") : `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}`;
}

interface Series {
  values: (number | null)[];
  upTo: number;
  breaches: number[];
  format: (v: number) => string;
  /** The limit line's label. */
  limit?: string;
}

/** What a line chart shows, for someone who cannot see it. The windows table has every value. */
export function describeSeries({ values, upTo, breaches, format, limit }: Series): string {
  const seen = values.slice(0, upTo + 1).flatMap((value, window) => (value === null ? [] : [{ value, window }]));
  if (seen.length === 0) return "Nothing measured yet.";
  const low = seen.reduce((a, b) => (b.value < a.value ? b : a));
  const high = seen.reduce((a, b) => (b.value > a.value ? b : a));
  const marked = breaches.filter((w) => w <= upTo);
  const range = low.value === high.value ? `${format(low.value)} in every window` : `From ${format(low.value)} to ${format(high.value)}, highest in window ${high.window}`;
  const dots = marked.length === 0 ? "No window is marked." : `Dots mark window${marked.length === 1 ? "" : "s"} ${spans(marked)}.`;
  return `${range}${limit ? `, with a ${limit}` : ""}. ${dots}`;
}
