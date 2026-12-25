import { mockRequest } from "./mocks";
import type { Evaluation, Health, IncidentItem, PolicyConfig, Run, RunDetail, Scenario } from "./types";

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
      detail = typeof json.detail === "string" ? json.detail : JSON.stringify(json.detail);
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
  evaluate: (seeds: number) => request<Evaluation>("POST", "/evaluate", { seeds }),
  reset: () => request<{ status: string }>("POST", "/reset"),
};
