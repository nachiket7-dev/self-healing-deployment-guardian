import { api } from "./api";
import type { Evaluation, EvaluationRow, PolicyConfig, Tunable } from "./types";

/** Values for the rules a person may change, by their name in the policy. */
export type Settings = Record<string, number>;

export interface TuningResult {
  settings: Settings;
  seeds: number;
  yours: Evaluation;
  base: Evaluation;
  /** Your settings again, with different counts of bad windows in a row. Includes `yours`. */
  sweep: Evaluation[];
}

const SWEEP = [1, 2, 3, 4, 5];

/** What each rule is called and what it trades off. */
export function settingText(name: string, cfg: PolicyConfig): { label: string; unit?: string; note: string } {
  switch (name) {
    case "breach_windows":
      return { label: "Bad windows in a row", note: "Then it rolls back. Fewer is quicker, but a short blip is enough to trigger it." };
    case "flap_breaches":
      return { label: `Or bad windows of the last ${cfg.flap_span}`, note: "Also rolls back. This catches a fault that comes and goes." };
    case "clear_windows":
      return { label: "Good windows to stand down", note: "After a bad window, how many good ones end the watch." };
    case "verify_windows":
      return { label: "Good windows to verify recovery", note: "More is surer, but recovery is confirmed later." };
    case "error_rate_limit":
      return { label: "Error limit", unit: "%", note: "A window with more errors than this is bad." };
    case "latency_multiple":
      return { label: "Latency limit, times normal", note: `A window slower than this is bad, if it is also above ${cfg.latency_floor_ms} ms.` };
    default:
      return { label: name, note: "" };
  }
}

const isPercent = (name: string) => name === "error_rate_limit";

/** A setting as a person types it: a share of requests is shown as a percentage. */
export const toText = (name: string, value: number) => String(isPercent(name) ? Number((value * 100).toFixed(4)) : value);

/** The value for what was typed, or null when the API would refuse it. */
export function parseSetting(text: string, rule: Tunable): number | null {
  if (text.trim() === "" || !Number.isFinite(Number(text))) return null;
  const value = isPercent(rule.name) ? Number((Number(text) / 100).toFixed(6)) : Number(text);
  return value >= rule.min && value <= rule.max && (!rule.whole || Number.isInteger(value)) ? value : null;
}

/** What to say when a typed value is refused. */
export const limitText = (rule: Tunable) => `Use ${rule.whole ? "a whole number" : "a number"} from ${toText(rule.name, rule.min)} to ${toText(rule.name, rule.max)}.`;

const same = (cfg: PolicyConfig, settings: Settings) => Object.entries(settings).every(([k, v]) => cfg[k as keyof PolicyConfig] === v);

/** Evaluate these settings, the defaults, and the same settings with other counts of bad windows in a row. */
export async function runTuning(settings: Settings, rules: Tunable[], seeds: number): Promise<TuningResult> {
  const defaults = Object.fromEntries(rules.map((r) => [r.name, r.default]));
  const counts = [...new Set([...SWEEP, settings.breach_windows])].sort((a, b) => a - b);
  const sweep = await Promise.all(counts.map((n) => api.evaluate(seeds, { ...settings, breach_windows: n })));
  const base = sweep.find((e) => same(e.config, defaults)) ?? (await api.evaluate(seeds, defaults));
  return { settings, seeds, yours: sweep[counts.indexOf(settings.breach_windows)], base, sweep };
}

const isFault = (r: EvaluationRow) => r.expected_outcome === "resolved" || r.expected_outcome === "unresolved";
/** The scenarios with a lasting fault, which should end in a rollback. */
export const faultRows = (e: Evaluation) => e.rows.filter(isFault);

/** Rollbacks over every run that should not have had one. */
export function falseRollbacks(e: Evaluation): { count: number; runs: number } {
  const calm = e.rows.filter((r) => !isFault(r));
  return { count: calm.reduce((n, r) => n + r.false_rollbacks, 0), runs: calm.reduce((n, r) => n + r.seeds, 0) };
}

export interface TradeoffPoint {
  /** Bad windows in a row. */
  count: number;
  /** Mean seconds to confirm the chosen fault, over the runs that caught it. */
  delay: number | null;
  caught: number;
  seeds: number;
  /** Share of the runs that should not roll back, but did. */
  falseRate: number;
  yours: boolean;
  base: boolean;
}

/** One point per evaluation for the chart. The default is added when it is not one of the sweep. */
export function tradeoff(result: TuningResult, scenario: string): TradeoffPoint[] {
  const all = result.sweep.includes(result.base) ? result.sweep : [...result.sweep, result.base];
  return all.map((e) => {
    const row = e.rows.find((r) => r.scenario === scenario)!;
    const { count, runs } = falseRollbacks(e);
    return {
      count: e.config.breach_windows,
      delay: row.detection_delay_s.mean,
      caught: row.detection_delay_s.n,
      seeds: row.seeds,
      falseRate: count / runs,
      yours: e === result.yours,
      base: e === result.base,
    };
  });
}

const list = (items: string[]) => (items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items.at(-1)}`);

/** Which counts miss the fault, and how often. Empty when every run caught it. */
export function missedText(points: TradeoffPoint[]): string {
  const byRate = new Map<string, Set<number>>();
  for (const p of points) {
    if (p.caught === p.seeds) continue;
    const rate = `${p.seeds - p.caught} of ${p.seeds}`;
    byRate.set(rate, (byRate.get(rate) ?? new Set()).add(p.count));
  }
  if (!byRate.size) return "";
  const parts = [...byRate].map(([rate, counts]) => `With ${list([...counts].map(String))} in a row, this fault was missed in ${rate} runs.`);
  return `${parts.join(" ")} A dot only counts the runs that caught it.`;
}

/** Says so when one rule makes another pointless. */
export function overruled(name: string, s: Settings): string | null {
  const pointless = name === "breach_windows" && s.breach_windows > s.flap_breaches;
  return pointless ? `This never applies: ${s.breach_windows} bad windows in a row already include ${s.flap_breaches}, so the next rule rolls back first.` : null;
}

/** The trade in words: how much sooner or later, at what cost, and anything that now ends wrong. */
export function compareText({ yours, base }: TuningResult): string {
  if (yours === base) return "These are the default settings. Change a number and run again to see what it costs.";
  const hard = (e: Evaluation) => e.rows.find((r) => r.scenario === "hard_fault")!;
  const [mine, normal] = [hard(yours).detection_delay_s.mean, hard(base).detection_delay_s.mean];
  const parts: string[] = [];
  if (mine === null || normal === null) parts.push("The hard fault was not caught.");
  else if (Math.abs(mine - normal) < 0.05) parts.push(`The hard fault is confirmed just as fast, after ${mine.toFixed(1)} s.`);
  else parts.push(`The hard fault is confirmed ${Math.abs(mine - normal).toFixed(1)} s ${mine < normal ? "sooner" : "later"}: ${mine.toFixed(1)} s, against ${normal.toFixed(1)} s by default.`);
  const { n } = hard(yours).detection_delay_s;
  if (n > 0 && n < hard(yours).seeds) parts.push(`That is over the ${n} of ${hard(yours).seeds} runs that caught it at all.`);
  const [a, b] = [falseRollbacks(yours), falseRollbacks(base)];
  parts.push(`${a.count} of ${a.runs} runs that should not roll back did, against ${b.count} by default.`);
  const wrong = faultRows(yours).filter((r) => r.matches_expected < r.seeds);
  if (wrong.length) parts.push(`Not every fault ended as it should: ${list(wrong.map((r) => `${r.title.toLowerCase()} did in ${r.matches_expected} of ${r.seeds} runs`))}.`);
  return parts.join(" ");
}
