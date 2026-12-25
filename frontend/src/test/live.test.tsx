import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { StateStrip } from "@/components/charts/StateStrip";
import { RunBadge } from "@/components/ui/Badge";
import { DataState } from "@/components/ui/DataState";
import { describeRun } from "@/lib/describe";
import { formatSeconds, modeLabel } from "@/lib/format";
import data from "@/lib/mock-data.json";
import { mockRequest } from "@/lib/mocks";
import type { IncidentItem, Run, RunDetail } from "@/lib/types";

const live = data.live as unknown as Record<string, RunDetail>;
const simulated = (data.runs as unknown as Record<string, RunDetail>).hard_fault;
const upTo = (run: RunDetail, n: number): RunDetail => ({ ...run, status: "running", windows: run.windows.slice(0, n), baseline: n < 4 ? null : run.baseline });

describe("a run without a result never looks like a healthy one", () => {
  it.each([["running", "Running"], ["failed", "Failed, no result"], ["interrupted", "Interrupted, no result"]] as const)("%s", (status, label) => {
    render(<RunBadge status={status} outcome="none" />);
    expect(screen.getByText(label)).toBeInTheDocument();
    expect(screen.queryByText("No incident")).not.toBeInTheDocument();
  });
  it("says why there is no result, and what was kept", () => {
    const cut = { ...simulated, windows: simulated.windows.slice(0, 7), outcome: "none" as const };
    expect(describeRun({ ...cut, status: "interrupted" })).toMatch(/backend stopped.*no result.*7 windows/i);
    expect(describeRun({ ...cut, status: "failed", error: "The live run stopped unexpectedly." })).toMatch(/no result.*stopped unexpectedly/i);
    expect(describeRun({ ...cut, windows: [], status: "interrupted" })).toMatch(/before the first window/i);
  });
});

describe("the running commentary follows the guardian", () => {
  const run = live.hard_fault;
  const at = (kind: string) => run.events.find((e) => e.kind === kind)!.window_index + 1;
  it.each([
    [0, /starting/i],
    [2, /learning what normal looks like/i],
    [5, /v1 is serving and healthy/i],
    [8, /v2 is serving and healthy/i],
    [at("suspect"), /a window breached. watching/i],
    [at("rollback_decided"), /back on v1. waiting for 3 healthy windows/i],
    [at("resolved"), /recovery was verified/i],
  ])("after %i windows", (n, text) => {
    expect(describeRun(upTo(run, n))).toMatch(text);
  });
  it("does not promise a recovery that is not verified", () => {
    const both = live.fault_in_both_versions;
    const n = both.events.find((e) => e.kind === "unresolved")!.window_index + 1;
    expect(describeRun(upTo(both, n))).toMatch(/needs a person/i);
  });
});

describe("a sped-up clock is labelled", () => {
  it("in the list of runs", () => {
    expect(modeLabel({ mode: "live", time_scale: 0.2 })).toBe("live at 5x speed");
    expect(modeLabel({ mode: "virtual", time_scale: 1 })).toBe("virtual");
  });
  it("without rounding noise", () => {
    expect(formatSeconds(3 / 0.2)).toBe("15 s"); // 14.999999999999998 in floating point
    expect(formatSeconds(2.34)).toBe("2.3 s");
  });
});

it("the strip shows the windows still to come", () => {
  render(<StateStrip windows={simulated.windows.slice(0, 10)} upTo={9} total={30} />);
  expect(screen.getAllByTitle(/not reached yet/)).toHaveLength(20);
});

it("a stopped backend behind the dev server gets a message that says what to do", async () => {
  vi.stubEnv("VITE_USE_MOCKS", "false");
  vi.resetModules();
  const { api } = await import("@/lib/api");
  vi.stubGlobal("fetch", async () => new Response("", { status: 502, statusText: "Bad Gateway" }));
  await expect(api.runs()).rejects.toThrow(/Cannot reach the backend. Start it/);
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

it("when a refresh fails, what was there stays on screen", async () => {
  let fail = false;
  function Harness() {
    const query = useQuery({ queryKey: ["r"], queryFn: async () => { if (fail) throw new Error("Cannot reach the backend."); return "window 12"; } });
    return <DataState query={query}>{(d) => <><p>{d}</p><button type="button" onClick={() => query.refetch()}>again</button></>}</DataState>;
  }
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><Harness /></MemoryRouter></QueryClientProvider>);
  expect(await screen.findByText("window 12")).toBeInTheDocument();
  fail = true;
  act(() => screen.getByRole("button", { name: "again" }).click());
  expect(await screen.findByRole("alert")).toHaveTextContent("Cannot reach the backend.");
  expect(screen.getByText("window 12")).toBeInTheDocument();
});

describe("mock mode plays a stored live run back like the API", () => {
  beforeEach(() => void vi.useFakeTimers());
  afterEach(() => void vi.useRealTimers());
  const call = async <T,>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> => {
    const reply = mockRequest<T>(method, path, body);
    reply.catch(() => undefined);
    await vi.advanceTimersByTimeAsync(200);
    return reply;
  };
  it("grows, never shows what has not happened, allows one at a time, and ends with a result", async () => {
    const { id } = await call<RunDetail>("POST", "/runs", { scenario: "hard_fault", mode: "live" });
    await expect(call("POST", "/runs", { scenario: "hard_fault", mode: "live" })).rejects.toThrow(`run ${id}`);
    await expect(call("POST", "/reset")).rejects.toThrow("live run is going");
    const seen: RunDetail[] = [];
    for (let i = 0; i < 40; i++) {
      const run = await call<RunDetail>("GET", `/runs/${id}`);
      seen.push(run);
      if (run.status === "finished") break;
      expect(run.matches_expected).toBeNull();
      expect(run.events.every((e) => e.window_index < run.windows.length)).toBe(true);
      expect(run.incidents.every((x) => x.closed_window === null || x.closed_window < run.windows.length)).toBe(true);
      if (!run.incidents.some((x) => x.outcome === "resolved")) expect(run.summary.time_to_recovery_s).toBeNull();
    }
    expect(seen.length).toBeGreaterThan(10);
    expect(seen.at(-1)).toMatchObject({ status: "finished", outcome: "resolved", matches_expected: true });
    expect((await call<Run[]>("GET", "/runs"))[0].status).toBe("finished");
    expect((await call<IncidentItem[]>("GET", "/incidents"))[0]).toMatchObject({ mode: "live", outcome: "resolved" });
  });
  it("refuses a scenario it has no live run for", async () => {
    await expect(call("POST", "/runs", { scenario: "healthy", mode: "live" })).rejects.toThrow("only has stored live runs");
  });
});
