import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { TradeoffChart } from "@/components/charts/TradeoffChart";
import data from "@/lib/mock-data.json";
import { compareText, falseRollbacks, limitText, missedText, overruled, parseSetting, toText, tradeoff, type TuningResult } from "@/lib/tuning";
import type { Evaluation, Tunable } from "@/lib/types";

const rules = Object.fromEntries((data.tunable as Tunable[]).map((r) => [r.name, r]));
const sweep = [1, 2, 3, 4, 5].map((n) => (data.tuning as unknown as Record<string, Evaluation>)[n]);
const [one, two, three, , five] = sweep;
const result = (yours: Evaluation, base = three): TuningResult => ({ settings: {}, seeds: 20, yours, base, sweep });

describe("typed settings", () => {
  it.each(["", " ", "0", "11", "2.5", "abc", "-1", "1e9"])("refuses %j bad windows", (text) => {
    expect(parseSetting(text, rules.breach_windows)).toBeNull();
  });
  it("shows the error limit as a percentage and reads it back exactly", () => {
    expect(toText("error_rate_limit", 0.05)).toBe("5");
    for (const typed of ["1", "7", "12.5", "50"]) {
      const value = parseSetting(typed, rules.error_rate_limit)!;
      expect(value).toBeCloseTo(Number(typed) / 100, 10);
      expect(toText("error_rate_limit", value)).toBe(typed);
    }
    expect(parseSetting("0.05", rules.error_rate_limit)).toBeNull(); // 0.05% is a likely slip, and below the limit
    expect(limitText(rules.error_rate_limit)).toBe("Use a number from 1 to 50.");
  });
});

describe("the comparison in words", () => {
  it("says what a quicker setting costs", () => {
    const text = compareText(result(two));
    expect(text).toContain("5.0 s sooner: 10.0 s, against 15.0 s by default");
    expect(text).toContain(`${falseRollbacks(two).count} of 80 runs that should not roll back did, against 0 by default`);
    expect(falseRollbacks(two).count).toBeGreaterThan(0);
  });
  it("says later for a slower one, and nothing changed for the default", () => {
    expect(compareText(result(five))).toContain("10.0 s later");
    expect(compareText(result(three))).toContain("These are the default settings");
  });
  it("names a fault that is no longer handled", () => {
    const broken = structuredClone(two);
    const row = broken.rows.find((r) => r.scenario === "flapping_fault")!;
    row.matches_expected = 4;
    expect(compareText({ ...result(broken), sweep: [one, broken, three] })).toContain("flapping fault did in 4 of 20 runs");
  });
  it("says when an average leaves out runs that missed the fault", () => {
    const partly = structuredClone(two);
    partly.rows.find((r) => r.scenario === "hard_fault")!.detection_delay_s.n = 12;
    expect(compareText({ ...result(partly), sweep: [one, partly, three] })).toContain("over the 12 of 20 runs that caught it at all");
    expect(compareText(result(two))).not.toContain("caught it at all");
  });
  it("says once which counts miss a fault", () => {
    const points = tradeoff(result(two), "hard_fault");
    expect(missedText(points)).toBe("");
    expect(missedText(points.map((p) => (p.count > 2 ? { ...p, caught: 0 } : p)))).toBe("With 3, 4 and 5 in a row, this fault was missed in 20 of 20 runs. A dot only counts the runs that caught it.");
  });
  it("warns when the second rule always fires first", () => {
    expect(overruled("breach_windows", { breach_windows: 8, flap_breaches: 5 })).toContain("never applies");
    expect(overruled("breach_windows", { breach_windows: 5, flap_breaches: 5 })).toBeNull();
    expect(overruled("verify_windows", { breach_windows: 8, flap_breaches: 5 })).toBeNull();
  });
});

describe("the trade-off chart", () => {
  it("names the default and your settings, and reads out every point", () => {
    render(<TradeoffChart title="Trade-off" points={tradeoff(result(two), "hard_fault")} />);
    const chart = screen.getByRole("img", { name: "Trade-off" });
    expect(chart).toHaveTextContent("yours");
    expect(chart).toHaveTextContent("default");
    expect(screen.getAllByRole("listitem")).toHaveLength(5);
    expect(screen.getByText(/^3 bad windows in a row, the default: confirmed after 15.0 s, 0% of good releases/)).toBeInTheDocument();
  });
  it("adds the default when your other settings moved it off the line", () => {
    const moved = structuredClone(three);
    const points = tradeoff({ ...result(two, moved) }, "hard_fault");
    expect(points).toHaveLength(6);
    expect(points.filter((p) => p.base)).toHaveLength(1);
  });
  it("does not draw a fault that was never caught, but still says so", () => {
    const blind = structuredClone(five);
    Object.assign(blind.rows.find((r) => r.scenario === "hard_fault")!.detection_delay_s, { n: 0, mean: null, sd: null });
    const { container } = render(<TradeoffChart title="Trade-off" points={tradeoff({ ...result(blind), sweep: [three, blind] }, "hard_fault")} />);
    expect(container.querySelectorAll("circle.fill-accent")).toHaveLength(0);
    expect(screen.getByText(/your settings: never confirmed/)).toBeInTheDocument();
  });
});
