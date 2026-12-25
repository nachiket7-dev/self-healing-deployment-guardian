/**
 * Mock backend for building UI without the API running (`npm run dev:mock`).
 *
 * The data in mock-data.json is real output from the backend (`scripts/export_mock_data.py`), so its
 * shape always matches the API. In mock mode the seed you choose is ignored: each scenario replays
 * the stored seed-42 run. Evaluation is the stored 20-seed table. Tuning is stored for the default settings
 * with 1 to 5 bad windows in a row, and anything else is refused rather than made up. Two live runs are
 * stored, and are played back a window at a time.
 */
import data from "./mock-data.json";
import type { Evaluation, Health, IncidentItem, PolicyConfig, Run, RunDetail, Scenario, Tunable } from "./types";

const scenarios = data.scenarios as unknown as Scenario[];
const templates = data.runs as unknown as Record<string, RunDetail>;
const evaluation = data.evaluation as unknown as Evaluation;
const tunable = data.tunable as unknown as Tunable[];
const tuning = data.tuning as unknown as Record<string, Evaluation>;
const liveTemplates = data.live as unknown as Record<string, RunDetail>;
const WINDOW_MS = 150; // how fast a stored live run is played back
const wait = (ms = 200) => new Promise((resolve) => setTimeout(resolve, ms));

let nextId = 1;
const runs: RunDetail[] = [];

function fail(status: number, message: string): never {
  throw Object.assign(new Error(message), { status });
}

function create(name: string, seed: number, from = templates): RunDetail {
  const template = from[name];
  if (!template) fail(404, `Unknown scenario '${name}'.`);
  const run: RunDetail = { ...template, id: nextId++, seed, created_at: new Date().toISOString().replace("Z", "") };
  runs.push(run);
  return run;
}

const started = new Map<number, number>(); // live runs being played back, and when each began

/** A live run as it looked after `n` windows. */
function soFar(run: RunDetail, n: number): RunDetail {
  const incidents = run.incidents
    .filter((i) => i.opened_window < n)
    .map((i) => (i.closed_window !== null && i.closed_window < n ? i : { ...i, outcome: "open" as const, closed_window: null, closed_t_s: null, rolled_back: run.windows.slice(0, n).some((w) => w.action === "rollback") }));
  const open = incidents.some((i) => i.outcome === "open");
  const rolledBack = incidents.some((i) => i.rolled_back);
  const outcome = open ? "open" : (incidents.at(-1)?.outcome ?? "none");
  return {
    ...run,
    status: "running",
    matches_expected: null,
    outcome,
    baseline: n >= run.config.baseline_windows ? run.baseline : null,
    windows: run.windows.slice(0, n),
    events: run.events.filter((e) => e.window_index < n),
    incidents,
    summary: { ...run.summary, outcome, rolled_back: rolledBack, windows: n, detection_delay_s: rolledBack ? run.summary.detection_delay_s : null, time_to_recovery_s: incidents.some((i) => i.outcome === "resolved") ? run.summary.time_to_recovery_s : null },
  };
}

/** The run as it stands now. */
function now(run: RunDetail): RunDetail {
  const began = started.get(run.id);
  if (began === undefined) return run;
  const n = Math.floor((Date.now() - began) / WINDOW_MS);
  if (n < run.total_windows) return soFar(run, n);
  started.delete(run.id);
  return run;
}

function refuseWhileLive() {
  const live = runs.map(now).find((r) => r.status === "running");
  if (live) fail(409, `A live run is going (run ${live.id}). Wait for it to finish, then try again.`);
}

const summary = (r: RunDetail): Run => {
  const { description: _d, baseline: _b, config: _c, fault_start_window: _f, deploy_window: _w, total_windows: _t, windows: _x, events: _e, incidents: _i, ...rest } = r;
  return rest;
};

export async function mockRequest<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  await wait();
  const out = (v: unknown) => v as T;
  if (method === "GET" && path === "/health") return out({ status: "ok", runs: runs.length, scenarios: scenarios.map((s) => s.name) } satisfies Health);
  if (method === "GET" && path === "/scenarios") return out(scenarios);
  if (method === "GET" && path === "/config") return out(evaluation.config satisfies PolicyConfig);
  if (method === "GET" && path === "/runs") return out(runs.slice().reverse().map(now).map(summary));
  if (method === "POST" && path === "/runs") {
    const b = body as { scenario: string; seed?: number; mode?: Run["mode"] };
    if (b.mode === "live") {
      refuseWhileLive();
      if (!liveTemplates[b.scenario]) fail(501, `Mock mode only has stored live runs for ${Object.values(liveTemplates).map((r) => r.title.toLowerCase()).join(" and ")}. Start the backend to run this one live.`);
      const run = create(b.scenario, b.seed ?? 42, liveTemplates);
      started.set(run.id, Date.now());
      return out(now(run));
    }
    return out(create(b.scenario, b.seed ?? 42));
  }
  const one = path.match(/^\/runs\/(\d+)$/);
  if (method === "GET" && one) {
    const run = runs.find((r) => r.id === Number(one[1]));
    return run ? out(now(run)) : fail(404, `Run ${one[1]} does not exist.`);
  }
  if (method === "GET" && path === "/incidents") {
    const items: IncidentItem[] = runs
      .slice()
      .reverse()
      .map(now)
      .flatMap((r) => r.incidents.map((i) => ({ run_id: r.id, scenario: r.scenario, title: r.title, number: i.number, outcome: i.outcome, rolled_back: i.rolled_back, opened_t_s: i.opened_t_s, closed_t_s: i.closed_t_s, seed: r.seed, mode: r.mode, time_scale: r.time_scale, status: r.status })));
    return out(items);
  }
  if (method === "GET" && path === "/config/tunable") return out(tunable);
  if (method === "POST" && path === "/evaluate") {
    const config = (body as { config?: Record<string, number> } | undefined)?.config;
    if (config) {
      const stored = tuning[config.breach_windows];
      const others = tunable.filter((t) => t.name !== "breach_windows" && config[t.name] !== t.default);
      return stored && !others.length ? out(stored) : fail(501, "Mock mode only has stored results for 1 to 5 bad windows in a row, with the other settings at their defaults. Start the backend to try anything else.");
    }
    const seeds = (body as { seeds?: number } | undefined)?.seeds ?? evaluation.seeds;
    return out({ ...evaluation, seeds: evaluation.seeds, requested_seeds: seeds });
  }
  if (method === "POST" && path === "/reset") {
    refuseWhileLive();
    runs.length = 0;
    return out({ status: "ok" });
  }
  return fail(404, `Mock route not implemented: ${method} ${path}`);
}
