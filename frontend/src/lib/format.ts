import type { Agg, GuardState, Outcome, Run, RunStatus, WindowRow } from "./types";

const MOMENT = { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false } as const;
const dateTime = new Intl.DateTimeFormat("en-GB", { ...MOMENT, timeZone: "UTC" });
const ownTime = new Intl.DateTimeFormat("en-GB", MOMENT);

/** The API sends naive UTC datetimes. Treat them as UTC so everyone sees the same time. */
export function formatDateTime(iso: string): string {
  const hasZone = /[zZ]|[+-]\d\d:\d\d$/.test(iso);
  return dateTime.format(new Date(hasZone ? iso : `${iso}Z`));
}

const day = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric" });
/** "27 December 2026" */
export const formatDay = (iso: string) => day.format(new Date(iso));

/** When something really happened, on the reader's own clock. */
export const formatOwnTime = (iso: string) => ownTime.format(new Date(iso));

export const formatPercent = (p: number | null | undefined, digits = 0) => (p === null || p === undefined ? "n/a" : `${(p * 100).toFixed(digits)}%`);
export const formatMs = (ms: number) => `${Math.round(ms)} ms`;
export const formatSeconds = (s: number | null | undefined) => (s === null || s === undefined ? "n/a" : `${Number(s.toFixed(1))} s`);

/** "15.0 ± 0.0 s", or "n/a" when no run produced a value. */
export function formatAgg(a: Agg): string {
  return a.mean === null || a.sd === null ? "n/a" : `${a.mean.toFixed(1)} ± ${a.sd.toFixed(1)} s`;
}

export const OUTCOME_LABEL: Record<Outcome, string> = {
  none: "No incident",
  dismissed: "Dismissed, no rollback",
  resolved: "Resolved",
  unresolved: "Unresolved, needs a person",
  open: "Still open",
};

export const STATUS_LABEL: Record<Exclude<RunStatus, "finished">, string> = {
  running: "Running",
  failed: "Failed, no result",
  interrupted: "Interrupted, no result",
};

/** "5x" for a run whose clock was shrunk to a fifth. */
export const formatSpeed = (timeScale: number) => `${Number((1 / timeScale).toFixed(1))}x`;
/** How a run was made. The speed matters: 3 s in a live run at 5x is 15 s in a simulated one. */
export const modeLabel = (r: Pick<Run, "mode" | "time_scale">) => (r.time_scale === 1 ? r.mode : `${r.mode} at ${formatSpeed(r.time_scale)} speed`);

export const STATE_LABEL: Record<GuardState, string> = {
  healthy: "Healthy",
  suspect: "Suspect",
  rollback: "Rolling back",
  verifying: "Verifying recovery",
  resolved: "Resolved",
  unresolved: "Unresolved",
};

/** The state to show for a window. A rollback starts and finishes inside one window, so that window shows the rollback. */
export const windowState = (w: Pick<WindowRow, "action" | "state_after">): GuardState => (w.action === "rollback" ? "rollback" : w.state_after);

/** The policy's word on one window. The first windows teach the baseline, so they are not judged. */
export const verdictLabel = (w: WindowRow) => (w.judged ? { healthy: "Healthy", breach: "Breach", no_data: "No data" }[w.verdict] : "Baseline");

export const DISAGREEMENT_LABEL = {
  anomaly_high_thresholds_ok: "Anomaly score is high but thresholds are healthy. No action is taken.",
  thresholds_breach_anomaly_low: "Thresholds breached but the anomaly score is low.",
} as const;
