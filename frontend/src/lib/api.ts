import { mockRequest } from "./mocks";
import type { Evaluation, Health, IncidentItem, PolicyConfig, Run, RunDetail, Scenario, Tunable } from "./types";

/** Set via `npm run dev:mock` (see .env.mock) to build UI without the backend. */
export const USE_MOCKS = import.meta.env.VITE_USE_MOCKS === "true";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

/** FastAPI sends a string, or a list of field problems when a value was refused. */
export function errorDetail(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (!Array.isArray(detail)) return JSON.stringify(detail);
  return detail.map((d: { loc: (string | number)[]; msg: string }) => `${d.loc.at(-1)}: ${d.msg}`).join(". ");
}

async function request<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  if (USE_MOCKS) return mockRequest<T>(method, path, body);
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "Cannot reach the backend. Start it with `uvicorn app.main:app --reload` in backend/.");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const json = await res.json();
      detail = errorDetail(json.detail);
    } catch {
      /* keep the status text */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<Health>("GET", "/health"),
  scenarios: () => request<Scenario[]>("GET", "/scenarios"),
  config: () => request<PolicyConfig>("GET", "/config"),
  runs: () => request<Run[]>("GET", "/runs"),
  run: (id: number) => request<RunDetail>("GET", `/runs/${id}`),
  runScenario: (scenario: string, seed = 42) => request<RunDetail>("POST", "/runs", { scenario, seed }),
  incidents: () => request<IncidentItem[]>("GET", "/incidents"),
  tunable: () => request<Tunable[]>("GET", "/config/tunable"),
  /** With `config`, the same table for other policy settings. It leaves out the anomaly score, which no setting changes. */
  evaluate: (seeds: number, config?: Record<string, number>) => request<Evaluation>("POST", "/evaluate", config ? { seeds, config, anomaly: false } : { seeds }),
  reset: () => request<{ status: string }>("POST", "/reset"),
};
