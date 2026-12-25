import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { StateStrip } from "@/components/charts/StateStrip";
import { Button } from "@/components/ui/Button";
import { ErrorState } from "@/components/ui/DataState";
import { SelectField } from "@/components/ui/Field";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/Table";
import { Announcer, announce } from "@/lib/announce";
import { describeSeries, spans } from "@/lib/describe";
import data from "@/lib/mock-data.json";
import type { RunDetail } from "@/lib/types";

const run = (data.runs as unknown as Record<string, RunDetail>).hard_fault;
afterEach(() => void vi.unstubAllGlobals());

it("a busy button keeps the focus and ignores presses", () => {
  const press = vi.fn();
  const { rerender } = render(<Button onClick={press}>Compare</Button>);
  const button = screen.getByRole("button", { name: "Compare" });
  button.focus();
  rerender(<Button onClick={press} busy>Compare</Button>);
  fireEvent.click(button);
  expect(button).toHaveFocus();
  expect(button).toHaveAttribute("aria-disabled", "true");
  expect(press).not.toHaveBeenCalled();
});

it("a busy submit button does not submit again", () => {
  const submit = vi.fn((e: React.FormEvent) => e.preventDefault());
  render(<form onSubmit={submit}><Button type="submit" busy>Compare</Button></form>);
  fireEvent.click(screen.getByRole("button"));
  expect(submit).not.toHaveBeenCalled();
});

it("says the same thing twice when it happens twice", () => {
  render(<Announcer />);
  act(() => announce("Done."));
  const first = screen.getByText("Done.");
  act(() => announce("Done."));
  expect(screen.getByText("Done.")).not.toBe(first); // a new element, or nobody hears it
});

it("trying again leaves the focus on the page when the button goes away", () => {
  const { rerender } = render(<main><ErrorState error={new Error("No answer.")} onRetry={() => {}} /></main>);
  const button = screen.getByRole("button", { name: "Try again" });
  button.focus();
  fireEvent.click(button);
  rerender(<main>Loading</main>);
  expect(screen.getByRole("main")).toHaveFocus();
});

it("a field is named by its label alone, not by what is chosen in it", () => {
  render(<SelectField label="Fault" options={[{ value: "a", label: "Hard fault" }]} />);
  expect(screen.getByText("Fault").textContent).toBe("Fault");
  expect(screen.getByRole("combobox", { name: "Fault" })).toBeInTheDocument();
});

it("the strip reads one short line per window, and one for all that are still to come", () => {
  render(<StateStrip windows={run.windows.slice(0, 12)} upTo={10} total={30} />);
  const items = within(screen.getByRole("list", { name: "State after each window" })).getAllByRole("listitem");
  expect(items).toHaveLength(12);
  expect(items[10]).toHaveAccessibleName(""); // no tooltip that is read on top of the text
  expect(items[10].querySelector(".visually-hidden")).toHaveTextContent("Window 10, v2, Rolling back");
  expect(items[11]).toHaveTextContent("19 windows not reached yet");
});

it("windows are named in spans", () => {
  expect([spans([]), spans([4]), spans([8, 9, 10]), spans([1, 2, 5, 8, 9, 10])]).toEqual(["", "4", "8 to 10", "1 to 2, 5 and 8 to 10"]);
});

it("a chart says in words what it shows, up to where the replay is", () => {
  const values = [100, null, 300, 962, 120];
  const say = (upTo: number, limit?: string) => describeSeries({ values, upTo, breaches: [3], format: (v) => `${v} ms`, limit });
  expect(say(4, "limit 400 ms")).toBe("From 100 ms to 962 ms, highest in window 3, with a limit 400 ms. Dots mark window 3.");
  expect(say(2, "limit 400 ms")).toBe("From 100 ms to 300 ms, highest in window 2, with a limit 400 ms. No window is marked.");
  expect(say(-1)).toBe("Nothing measured yet.");
  expect(describeSeries({ values: [0, 0], upTo: 1, breaches: [], format: (v) => `${v}%` })).toBe("0% in every window. No window is marked.");
});

it("a table keeps its roles when a phone lays it out as blocks, and names each row", () => {
  render(
    <Table caption="Runs">
      <THead><TR><TH>Scenario</TH><TH>Outcome</TH></TR></THead>
      <TBody><TR><TD head>Hard fault</TD><TD label="Outcome">Resolved</TD></TR></TBody>
    </Table>,
  );
  for (const [role, tag] of [["table", "TABLE"], ["rowgroup", "THEAD"], ["row", "TR"], ["columnheader", "TH"], ["rowheader", "TH"], ["cell", "TD"]]) {
    const el = screen.getAllByRole(role)[0];
    expect([el.tagName, el.getAttribute("role")]).toEqual([tag, role]); // Safari forgets the built-in role
  }
});

it("a table that scrolls sideways can be scrolled with the keyboard, and only then is a stop", () => {
  vi.stubGlobal("ResizeObserver", class { constructor(private run: () => void) {} observe() { this.run(); } disconnect() {} });
  const wide = vi.spyOn(Element.prototype, "scrollWidth", "get").mockReturnValue(900);
  const seen = vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(300);
  const table = <Table caption="Every window"><TBody><TR><TD>1</TD></TR></TBody></Table>;
  render(table);
  expect(screen.getByRole("region", { name: "Every window" })).toHaveAttribute("tabindex", "0");
  seen.mockReturnValue(900);
  render(table);
  expect(screen.getAllByRole("region")).toHaveLength(1);
  wide.mockRestore();
  seen.mockRestore();
});
