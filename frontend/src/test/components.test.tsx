import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { SeriesChart } from "@/components/charts/SeriesChart";
import { StateStrip } from "@/components/charts/StateStrip";
import { SandboxBanner } from "@/components/domain/SandboxBanner";
import { Timeline } from "@/components/domain/Timeline";
import { OutcomeBadge } from "@/components/ui/Badge";
import { DataState } from "@/components/ui/DataState";
import { errorDetail } from "@/lib/api";
import { describeRun } from "@/lib/describe";
import { formatAgg, formatSeconds } from "@/lib/format";
import data from "@/lib/mock-data.json";
import { MAX_SEED, parseSeed } from "@/lib/seed";
import type { RunDetail } from "@/lib/types";

const runs = data.runs as unknown as Record<string, RunDetail>;

function Harness({ fn, isEmpty }: { fn: () => Promise<string[]>; isEmpty?: (d: string[]) => boolean }) {
  const query = useQuery({ queryKey: ["t"], queryFn: fn });
  return (
    <DataState query={query} isEmpty={isEmpty} empty={<p>Nothing here yet</p>}>
      {(items) => <p>{items.join(",")}</p>}
    </DataState>
  );
}
const wrap = (ui: React.ReactNode) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter>{ui}</MemoryRouter>
  </QueryClientProvider>
);

describe("sandbox banner", () => {
  it.each([["/", /real releases of a small demo shop/i], ["/lab", /sandbox demo service/i], ["/runs/1", /nothing here touches a real system/i]])("is always on screen, and true for the page %s", (path, text) => {
    render(<MemoryRouter initialEntries={[path]}><SandboxBanner /></MemoryRouter>);
    expect(screen.getByRole("complementary")).toHaveTextContent(text);
  });
});

describe("DataState draws all four states", () => {
  it("loading", () => {
    render(wrap(<Harness fn={() => new Promise(() => undefined)} />));
    expect(screen.getByRole("status")).toBeInTheDocument();
  });
  it("full", async () => {
    render(wrap(<Harness fn={async () => ["a", "b"]} />));
    expect(await screen.findByText("a,b")).toBeInTheDocument();
  });
  it("empty", async () => {
    render(wrap(<Harness fn={async () => []} isEmpty={(d) => d.length === 0} />));
    expect(await screen.findByText("Nothing here yet")).toBeInTheDocument();
  });
  it("error, with the reason and a way to retry", async () => {
    render(wrap(<Harness fn={async () => { throw new Error("Cannot reach the backend."); }} />));
    expect(await screen.findByRole("alert")).toHaveTextContent("Cannot reach the backend.");
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});

describe("an unresolved incident is never shown as success", () => {
  it("labels it as needing a person", () => {
    render(<OutcomeBadge outcome="unresolved" />);
    expect(screen.getByText(/needs a person/i)).toBeInTheDocument();
    expect(screen.queryByText("Resolved")).not.toBeInTheDocument();
  });
  it("the summary of a fault in both versions does not claim recovery", () => {
    const text = describeRun(runs.fault_in_both_versions);
    expect(text).toMatch(/not verified/i);
    expect(text).not.toMatch(/recovery was verified \d/i);
  });
  it("a run that ended mid-recovery says so, and does not claim nothing happened", () => {
    const run = runs.hard_fault;
    const text = describeRun({ ...run, outcome: "open", summary: { ...run.summary, outcome: "open", rolled_back: true, time_to_recovery_s: null } });
    expect(text).toMatch(/ended before recovery was verified/i);
    expect(text).not.toMatch(/took no action|recovery was verified \d/i);
  });
  it("a run that ended while watching a breach has no result yet", () => {
    const run = runs.transient_spike;
    const text = describeRun({ ...run, outcome: "open", summary: { ...run.summary, outcome: "open", rolled_back: false } });
    expect(text).toMatch(/still watching a breach/i);
    expect(text).not.toMatch(/took no action/i);
  });
  it("when v1 itself fails, the summary does not claim a switch back to v1", () => {
    const run = runs.fault_in_both_versions;
    const incidents = [{ ...run.incidents[0], rolled_back: false }];
    const text = describeRun({ ...run, incidents });
    expect(text).toMatch(/v1 was already serving/i);
    expect(text).toMatch(/needs a person/i);
    expect(text).not.toMatch(/went back to v1/i);
  });
  it("the summary of a resolved run states the measured times", () => {
    expect(describeRun(runs.hard_fault)).toMatch(/confirmed after 15 s/);
  });
});

describe("wording", () => {
  it("never claims a root cause in any timeline", () => {
    for (const run of Object.values(runs)) {
      const { container } = render(<Timeline events={run.events} />);
      expect(container.textContent?.toLowerCase()).not.toContain("root cause");
    }
  });
  it("shows the reason for each timeline entry", () => {
    render(<Timeline events={runs.hard_fault.events} />);
    expect(screen.getByText(/breaching windows in a row/i)).toBeInTheDocument();
  });
});

describe("charts", () => {
  it("marks every breaching window and names the chart for screen readers", () => {
    const { container } = render(
      <SeriesChart title="p95 latency by window" yLabel="p95" values={[100, 120, 900, 950]} breaches={[2, 3]} limit={{ value: 400, label: "limit" }} format={(v) => String(v)} />,
    );
    expect(screen.getByRole("img", { name: "p95 latency by window" })).toBeInTheDocument();
    expect(container.querySelectorAll("circle")).toHaveLength(2);
  });
  it("replay hides windows that have not happened yet", () => {
    const { container } = render(<SeriesChart title="t" yLabel="y" values={[1, 2, 3, 4]} breaches={[3]} format={String} upTo={1} />);
    expect(container.querySelectorAll("circle")).toHaveLength(0);
  });
  it("the state strip gives each window a text label", () => {
    render(<StateStrip windows={runs.hard_fault.windows} upTo={runs.hard_fault.windows.length - 1} />);
    expect(screen.getAllByText(/Window \d+, v[12], /).length).toBe(runs.hard_fault.windows.length);
    expect(screen.getAllByText(/Window \d+, v2, Rolling back/)).toHaveLength(1);
  });
});

describe("seeds", () => {
  it("accepts what the API accepts and refuses the rest", () => {
    for (const ok of ["0", "42", String(MAX_SEED)]) expect(parseSeed(ok)).toBe(Number(ok));
    for (const bad of ["", "-1", "1.5", "1e5", "abc", String(MAX_SEED + 1)]) expect(parseSeed(bad)).toBeNull();
  });
});

describe("errors from the API", () => {
  it("names the field that was refused instead of showing raw JSON", () => {
    expect(errorDetail([{ loc: ["body", "seed"], msg: "Input should be greater than or equal to 0" }])).toBe("seed: Input should be greater than or equal to 0");
    expect(errorDetail("Run 9 does not exist.")).toBe("Run 9 does not exist.");
  });
});

describe("formatting", () => {
  it("formats mean and spread, or n/a when nothing was measured", () => {
    expect(formatAgg({ n: 20, mean: 15, sd: 0 })).toBe("15.0 ± 0.0 s");
    expect(formatAgg({ n: 0, mean: null, sd: null })).toBe("n/a");
    expect(formatSeconds(null)).toBe("n/a");
  });
});
