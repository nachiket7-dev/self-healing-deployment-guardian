/**
 * Mock backend for building UI without the API running (`npm run dev:mock`).
 *
 * The data in mock-data.json is real output from the backend (`scripts/export_mock_data.py`), so its
 * shape always matches the API. In mock mode the seed you choose is ignored: each scenario replays
 * the stored seed-42 run. Evaluation is the stored 20-seed table. Tuning is stored for the default settings
 * with 1 to 5 bad windows in a row, and anything else is refused rather than made up.
 */
import data from "./mock-data.json";
import type { Evaluation, Health, IncidentItem, PolicyConfig, Run, RunDetail, Scenario, Tunable } from "./types";

const scenarios = data.scenarios as unknown as Scenario[];
const templates = data.runs as unknown as Record<string, RunDetail>;
const evaluation = data.evaluation as unknown as Evaluation;
const tunable = data.tunable as unknown as Tunable[];
const tuning = data.tuning as unknown as Record<string, Evaluation>;
const wait = (ms = 200) => new Promise((resolve) => setTimeout(resolve, ms));

let nextId = 1;
const runs: RunDetail[] = [];

function fail(status: number, message: string): never {
  throw Object.assign(new Error(message), { status });
}

function create(name: string, seed: number): RunDetail {
  const template = templates[name];
  if (!template) fail(404, `Unknown scenario '${name}'.`);
  const run: RunDetail = { ...template, id: nextId++, seed, created_at: new Date().toISOString().replace("Z", "") };
  runs.push(run);
  return run;
}

const summary = (r: RunDetail): Run => {
  const { description: _d, baseline: _b, config: _c, fault_start_window: _f, deploy_window: _w, windows: _x, events: _e, incidents: _i, ...rest } = r;
  return rest;
};

export async function mockRequest<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  await wait();
  const out = (v: unknown) => v as T;
  if (method === "GET" && path === "/health") return out({ status: "ok", runs: runs.length, scenarios: scenarios.map((s) => s.name) } satisfies Health);
  if (method === "GET" && path === "/scenarios") return out(scenarios);
  if (method === "GET" && path === "/config") return out(evaluation.config satisfies PolicyConfig);
  if (method === "GET" && path === "/runs") return out(runs.slice().reverse().map(summary));
  if (method === "POST" && path === "/runs") {
    const b = body as { scenario: string; seed?: number };
    return out(create(b.scenario, b.seed ?? 42));
  }
  const one = path.match(/^\/runs\/(\d+)$/);
  if (method === "GET" && one) {
    const run = runs.find((r) => r.id === Number(one[1]));
    return run ? out(run) : fail(404, `Run ${one[1]} does not exist.`);
  }
  if (method === "GET" && path === "/incidents") {
    const items: IncidentItem[] = runs
      .slice()
      .reverse()
      .flatMap((r) => r.incidents.map((i) => ({ run_id: r.id, scenario: r.scenario, title: r.title, number: i.number, outcome: i.outcome, rolled_back: i.rolled_back, opened_t_s: i.opened_t_s, closed_t_s: i.closed_t_s, seed: r.seed })));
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
    runs.length = 0;
    return out({ status: "ok" });
  }
  return fail(404, `Mock route not implemented: ${method} ${path}`);
}
