/** API shapes. These mirror backend/app/schemas.py by hand. `npm run gen:api` can generate exact types. */

export type Outcome = "none" | "dismissed" | "resolved" | "unresolved" | "open";
export type Verdict = "healthy" | "breach" | "no_data";
/** A live run is "running" until it has a result. "failed" and "interrupted" runs never got one. */
export type RunStatus = "running" | "finished" | "failed" | "interrupted";
export type GuardState = "healthy" | "suspect" | "rollback" | "verifying" | "resolved" | "unresolved";

export interface Scenario {
  name: string;
  title: string;
  description: string;
  expected_outcome: Outcome;
  total_windows: number;
  deploy_window: number;
  fault_kind: string;
  fault_start_window: number;
}

export interface WindowRow {
  idx: number;
  version: "v1" | "v2";
  t_start_s: number;
  t_end_s: number;
  requests: number;
  error_rate: number;
  p50_ms: number;
  p95_ms: number;
  verdict: Verdict;
  reasons: string[];
  state_before: GuardState;
  state_after: GuardState;
  action: "none" | "rollback";
  anomaly_score: number | null;
  disagreement: "anomaly_high_thresholds_ok" | "thresholds_breach_anomaly_low" | null;
  judged: boolean;
}

export interface TimelineEvent {
  seq: number;
  incident: number | null;
  window_index: number;
  t_s: number;
  kind: string;
  label: string;
  reason: string;
}

export interface Incident {
  number: number;
  outcome: Outcome;
  rolled_back: boolean;
  opened_window: number;
  opened_t_s: number;
  closed_window: number | null;
  closed_t_s: number | null;
}

export interface RunSummaryStats {
  outcome: Outcome;
  rolled_back: boolean;
  false_rollback: boolean;
  fault_start_s: number | null;
  first_breach_delay_s: number | null;
  detection_delay_s: number | null;
  time_to_recovery_s: number | null;
  windows: number;
  anomaly_first_alert_delay_s: number | null;
  anomaly_false_alert_windows: number;
}

export interface Run {
  id: number;
  scenario: string;
  title: string;
  seed: number;
  mode: "virtual" | "live";
  created_at: string;
  outcome: Outcome;
  expected_outcome: Outcome;
  /** null until the run has finished */
  matches_expected: boolean | null;
  status: RunStatus;
  /** 0.2 means the clock and every latency were shrunk to a fifth, so a live run does not take minutes. */
  time_scale: number;
  error: string | null;
  summary: RunSummaryStats;
}

export interface PolicyConfig {
  window_seconds: number;
  min_requests: number;
  no_signal_windows: number;
  error_rate_limit: number;
  error_margin: number;
  latency_multiple: number;
  latency_floor_ms: number;
  request_timeout_ms: number;
  breach_windows: number;
  flap_breaches: number;
  flap_span: number;
  clear_windows: number;
  verify_windows: number;
  verify_timeout_windows: number;
  baseline_windows: number;
  route_windows: number;
  route_requests: number;
  anomaly_high: number;
}

export interface RunDetail extends Run {
  description: string;
  /** null until the first windows have been measured */
  baseline: { p95_ms: number; error_rate: number } | null;
  config: PolicyConfig;
  fault_start_window: number | null;
  deploy_window: number;
  total_windows: number;
  windows: WindowRow[];
  events: TimelineEvent[];
  incidents: Incident[];
}

export interface IncidentItem {
  run_id: number;
  scenario: string;
  title: string;
  number: number;
  outcome: Outcome;
  rolled_back: boolean;
  opened_t_s: number;
  closed_t_s: number | null;
  seed: number;
  mode: Run["mode"];
  time_scale: number;
  status: RunStatus;
}

export interface Agg {
  n: number;
  mean: number | null;
  sd: number | null;
}

export interface EvaluationRow {
  scenario: string;
  title: string;
  expected_outcome: Outcome;
  seeds: number;
  outcomes: Record<string, number>;
  rollbacks: number;
  false_rollbacks: number;
  first_breach_delay_s: Agg;
  detection_delay_s: Agg;
  time_to_recovery_s: Agg;
  anomaly_first_alert_delay_s: Agg;
  anomaly_false_alert_windows: Agg;
  matches_expected: number;
}

export interface Evaluation {
  seeds: number;
  rows: EvaluationRow[];
  config: PolicyConfig;
}

/** A rule the tuning page may change, with the limits the API enforces. */
export interface Tunable {
  name: string;
  default: number;
  min: number;
  max: number;
  whole: boolean;
}

export interface Health {
  status: "ok";
  runs: number;
  scenarios: string[];
}
