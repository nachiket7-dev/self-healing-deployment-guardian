import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Topology, dotGap } from "@/components/charts/Topology";
import { describeWindow } from "@/lib/describe";
import data from "@/lib/mock-data.json";
import type { RunDetail, WindowRow } from "@/lib/types";

const runs = data.runs as unknown as Record<string, RunDetail>;
const draw = (run: RunDetail, upTo: number, moving = false) => {
  const { container } = render(<Topology windows={run.windows} upTo={upTo} moving={moving} />);
  const one = (selector: string) => container.querySelector(selector)!;
  return { container, node: (v: string) => one(`[data-node="${v}"]`), edge: (v: string) => one(`[data-edge="${v}"]`) };
};
const rollbackAt = (run: RunDetail) => run.windows.find((w) => w.action === "rollback")!.idx;

describe("the diagram follows the window it is given", () => {
  it.each(Object.keys(runs))("%s: traffic goes to the version that served each window", (name) => {
    for (const w of runs[name].windows) {
      const { edge, container } = draw(runs[name], w.idx);
      const other = w.version === "v1" ? "v2" : "v1";
      expect(edge(w.version)).toHaveAttribute("data-active", "true");
      expect(edge(other)).toHaveAttribute("data-active", "false");
      container.remove();
    }
  });
  it("switches from a failing v2 to v1 right after the rollback", () => {
    const at = rollbackAt(runs.hard_fault);
    const before = draw(runs.hard_fault, at);
    expect(before.node("v2")).toHaveAttribute("data-tone", "bad");
    expect(before.node("v2")).toHaveTextContent("Breaching");
    expect(before.node("v1")).toHaveTextContent("No traffic");
    const after = draw(runs.hard_fault, at + 1);
    expect(after.node("v1")).toHaveAttribute("data-tone", "cool");
    expect(after.node("v2")).toHaveTextContent("No traffic");
  });
  it("turns green only once recovery is verified", () => {
    const run = runs.hard_fault;
    const verified = run.events.find((e) => e.kind === "resolved")!.window_index;
    expect(draw(run, verified - 1).node("v1")).toHaveAttribute("data-tone", "cool");
    const { node } = draw(run, verified);
    expect(node("v1")).toHaveAttribute("data-tone", "ok");
    expect(node("v1")).toHaveTextContent("Recovery verified");
  });
  it("leaves v1 failing when the fault is in both versions", () => {
    const run = runs.fault_in_both_versions;
    for (const upTo of [rollbackAt(run) + 1, run.windows.length - 1]) expect(draw(run, upTo).node("v1")).toHaveAttribute("data-tone", "bad");
    expect(draw(run, run.windows.length - 1).node("v1")).toHaveTextContent("Needs a person");
  });
  it("never shows an unresolved incident as healthy, even in a good window", () => {
    const w: WindowRow = { ...runs.hard_fault.windows.at(-1)!, idx: 0, verdict: "healthy", state_after: "unresolved" };
    const { node } = draw({ ...runs.hard_fault, windows: [w] }, 0);
    expect(node("v1")).toHaveAttribute("data-tone", "bad");
    expect(node("v1")).toHaveTextContent("Needs a person");
  });
  it("has something to draw before the first window", () => {
    const { node } = draw({ ...runs.hard_fault, windows: [] }, -1);
    expect(node("v1")).toHaveTextContent("No traffic");
    expect(screen.getByText("Waiting for the first window.")).toBeInTheDocument();
  });
});

describe("dots stand for requests", () => {
  it("are further apart when there are fewer, and gone when there are none", () => {
    expect(dotGap(50, 100)).toBeGreaterThan(dotGap(100, 100)!);
    expect(dotGap(200, 100)).toBeLessThan(dotGap(100, 100)!);
    expect(dotGap(0, 100)).toBeNull();
  });
  it("do not jump about for the ordinary difference between two windows", () => {
    expect(dotGap(92, 100)).toBe(dotGap(108, 100));
  });
  it("only move while something is happening", () => {
    const flow = (moving: boolean) => (draw(runs.hard_fault, 9, moving).container.querySelector("[data-dots]") as SVGElement).style.animationPlayState;
    expect(flow(true)).toBe("running");
    expect(flow(false)).toBe("paused");
  });
});

describe("the same thing in words", () => {
  const run = runs.hard_fault;
  const at = rollbackAt(run);
  it.each([
    [0, /^Window 0: \d+ requests went to v1, p95 \d+\sms, error rate [\d.]+%\. The guardian was still learning/],
    [6, /went to v2.*Within the limits\.$/],
    [at - 1, /went to v2.*watching/],
    [at, /went to v2.*sustained, so the router switches back to v1/],
    [at + 1, /went to v1.*counts towards verifying/],
    [run.windows.length - 1, /went to v1.*recovery was verified/i],
  ])("window %i", (i, text) => expect(describeWindow(run.windows[i])).toMatch(text));
  it("says when a person is needed", () => {
    expect(describeWindow(runs.fault_in_both_versions.windows.at(-1)!)).toMatch(/needs a person/);
  });
  it("does not count leftover v2 requests or a bad window towards recovery", () => {
    const w = run.windows[at + 1];
    expect(describeWindow({ ...w, version: "v2" })).toMatch(/does not count towards recovery/);
    expect(describeWindow({ ...w, verdict: "breach" })).toMatch(/does not count towards recovery/);
  });
  it("does not invent a latency for a window without requests", () => {
    const text = describeWindow({ ...run.windows[6], requests: 0, p95_ms: 0, verdict: "no_data" });
    expect(text).toMatch(/no requests/);
    expect(text).not.toMatch(/0\sms/);
  });
});
