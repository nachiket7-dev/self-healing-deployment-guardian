import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { expect, it } from "vitest";

import { App } from "@/App";

const Where = () => <output data-testid="address">{useLocation().pathname + useLocation().search}</output>;
const open = (address: string) =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[address]}><App /><Where /></MemoryRouter>
    </QueryClientProvider>,
  );
const current = (menu: string) => {
  const nav = screen.queryByRole("navigation", { name: menu });
  return nav && within(nav).getAllByRole("link").flatMap((link) => (link.hasAttribute("aria-current") ? [`${link.textContent}: ${link.getAttribute("aria-current")}`] : []));
};

it.each([
  ["/", "Release room", ["Release room: page"], null],
  ["/lab", "Scenarios", ["Lab: page"], ["Scenarios: page"]],
  ["/incidents", "Incidents", ["Lab: true"], ["Incidents: page"]],
  ["/runs/7", "Run 7", ["Lab: true"], ["Scenarios: true"]],
  ["/nowhere", "Page not found", [], null],
])("the menus say where you are on %s", (address, title, main, lab) => {
  open(address);
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(title);
  expect(current("Main")).toEqual(main);
  expect(current("Lab")).toEqual(lab);
});

it("still knows the address that the release room had before it was the first page", () => {
  open("/release?live=1&release=3");
  expect(screen.getByTestId("address")).toHaveTextContent("/?live=1&release=3");
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Release room");
});
