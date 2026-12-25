import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { cellAt, pointAt } from "@/components/charts/focus";
import data from "@/lib/mock-data.json";
import type { RunDetail } from "@/lib/types";
import { RunDetailPage } from "@/pages/RunDetailPage";

const run = (data.runs as unknown as Record<string, RunDetail>).hard_fault;
const ROLLBACK = run.windows.find((w) => w.action === "rollback")!.idx;

function open(shown: RunDetail = run) {
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  client.setQueryData(["run", 1], shown);
  const { container } = render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/runs/1"]}>
        <Routes><Route path="runs/:id" element={<RunDetailPage />} /></Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  const marked = (part: string) => [...container.querySelectorAll(`[data-part="${part}"][data-focus="true"]`)];
  const row = (idx: number) => within(screen.getByRole("table", { hidden: true })).getAllByRole("row", { hidden: true })[idx + 1];
  /** Which window each part of the page marks, or null for none. */
  const everywhere = () => ({
    strip: marked("cell").map((e) => Number(e.getAttribute("data-window"))),
    row: marked("row").map((e) => Number(e.getAttribute("data-window"))),
    charts: [...container.querySelectorAll('[data-part="readout"]')].map((e) => Number(e.textContent!.match(/Window (\d+)/)?.[1] ?? NaN)),
    lines: container.querySelectorAll('[data-part="crosshair"]').length,
    timeline: [...new Set(marked("event").map((e) => Number(e.getAttribute("data-window"))))],
    diagram: Number(container.textContent!.match(/Window (\d+): \d+ requests went/)![1]),
  });
  return { container, row, everywhere, slider: () => screen.getByRole("slider") };
}
const MOUSE = { pointerType: "mouse" };
const TOUCH = { pointerType: "touch" };
const NOTHING = { strip: [], row: [], charts: [NaN, NaN, NaN], lines: 0, timeline: [], diagram: 29 };
const at = (n: number, timeline: number[] = []) => ({ strip: [n], row: [n], charts: [n, n, n], lines: 3, timeline, diagram: n });

describe("one window is marked everywhere", () => {
  it("starts with nothing marked", () => expect(open().everywhere()).toEqual(NOTHING));

  it("from a table row, and lets go when the pointer leaves", () => {
    const { row, everywhere } = open();
    fireEvent.pointerMove(row(ROLLBACK), MOUSE);
    expect(everywhere()).toEqual(at(ROLLBACK, [ROLLBACK]));
    fireEvent.pointerLeave(row(ROLLBACK), MOUSE);
    expect(everywhere()).toEqual(NOTHING);
  });

  it("from a timeline entry", () => {
    const { everywhere } = open();
    const entry = screen.getByText("Sustained breach, rolling back").closest("[data-part=event]")!;
    fireEvent.pointerMove(entry, MOUSE);
    expect(everywhere()).toEqual(at(ROLLBACK, [ROLLBACK]));
  });

  it("from the slider, so the keyboard can do all of it", () => {
    const { slider, everywhere } = open();
    fireEvent.change(slider(), { target: { value: "8" } });
    expect(everywhere()).toEqual(at(8, [8]));
    expect(slider()).toHaveAttribute("aria-valuetext", expect.stringMatching(/^Window 8: .*went to v2/));
  });

  it("goes back to the slider's window when the pointer leaves", () => {
    const { slider, row, everywhere } = open();
    fireEvent.change(slider(), { target: { value: "12" } });
    fireEvent.pointerMove(row(4), MOUSE);
    expect(everywhere()).toEqual(at(4));
    fireEvent.pointerLeave(row(4), MOUSE);
    expect(everywhere()).toEqual(at(12));
  });

  it("keeps a tapped window after the finger is lifted, until the slider moves", () => {
    const { slider, row, everywhere } = open();
    fireEvent.pointerDown(row(7), TOUCH);
    fireEvent.pointerLeave(row(7), TOUCH);
    expect(everywhere()).toEqual(at(7));
    fireEvent.change(slider(), { target: { value: "11" } });
    expect(everywhere()).toEqual(at(11));
  });

  it("is not taken over by something that slides under a resting mouse", () => {
    const { slider, row, everywhere } = open();
    fireEvent.change(slider(), { target: { value: "12" } });
    fireEvent.pointerEnter(row(4), MOUSE); // what a browser sends when the page moves and the mouse does not
    expect(everywhere()).toEqual(at(12));
  });

  it("never marks a window the replay has not reached", () => {
    const { slider, row, everywhere } = open();
    fireEvent.pointerDown(row(20), TOUCH);
    fireEvent.change(slider(), { target: { value: "5" } });
    expect(everywhere()).toEqual(at(5));
  });
});

describe("the readout gives the measured value and the verdict", () => {
  it("for each chart", () => {
    const { container, row } = open();
    fireEvent.pointerMove(row(ROLLBACK), MOUSE);
    const [latency, errors, anomaly] = [...container.querySelectorAll('[data-part="readout"]')].map((e) => e.textContent);
    expect(latency).toMatch(/Window 10\s*962 ms\s*Breach/);
    expect(errors).toMatch(/Window 10\s*20\.9%\s*Breach/);
    expect(anomaly).toMatch(/Window 10\s*0\.\d\d/);
  });
  it("does not make up a value for a window without requests", () => {
    const quiet = structuredClone(run);
    Object.assign(quiet.windows[9], { requests: 0, p95_ms: 0, error_rate: 0, verdict: "no_data", anomaly_score: null });
    const { container, row } = open(quiet);
    fireEvent.pointerMove(row(9), MOUSE);
    expect(container.querySelector('[data-part="readout"]')).toHaveTextContent(/Window 9\s*no value\s*No data/);
  });
});

describe("during a replay", () => {
  afterEach(() => void vi.useRealTimers());
  it("the marker is the replay's cursor, and the diagram ignores the pointer", () => {
    vi.useFakeTimers();
    const { row, everywhere } = open();
    act(() => screen.getByRole("button", { name: "Replay" }).click());
    act(() => void vi.advanceTimersByTime(450 * 6));
    expect(everywhere()).toEqual(at(6, [6]));
    fireEvent.pointerMove(row(2), MOUSE);
    expect(everywhere()).toEqual({ ...at(2), diagram: 6 });
    fireEvent.pointerLeave(row(2), MOUSE);
    act(() => void vi.advanceTimersByTime(450 * 40));
    expect(everywhere()).toEqual(NOTHING);
  });
});

describe("which window is under the pointer", () => {
  it("is the nearest point on a chart", () => {
    const near = (x: number) => pointAt(x, { left: 64, right: 628, count: 30 });
    expect([near(64), near(628), near(64 + 564 / 29)]).toEqual([0, 29, 1]);
    expect([near(72), near(75)]).toEqual([0, 1]);
    expect([near(20), near(640)]).toEqual([null, 29]); // the axis labels are not a window
  });
  it("is the cell itself on the strip", () => {
    expect([cellAt(0, 300, 30), cellAt(9.9, 300, 30), cellAt(10, 300, 30), cellAt(299.9, 300, 30)]).toEqual([0, 0, 1, 29]);
    expect([cellAt(-1, 300, 30), cellAt(301, 300, 30)]).toEqual([null, null]);
  });
});
