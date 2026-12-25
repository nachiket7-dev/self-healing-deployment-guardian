import { expect, test } from "@playwright/test";

import { clippedChartText, hiddenDots, openPage, overlappingText, runScenario, sidewaysScroll } from "./helpers";

test("a hard fault is rolled back, and its timeline says recovery was verified", async ({ page }) => {
  await runScenario(page, "Hard fault");
  await expect(page.getByRole("group", { name: "Outcome" })).toContainText("Resolved");
  for (const entry of ["Breach seen, watching", "Sustained breach, rolling back", "Traffic switched back to v1", "Recovery verified, incident resolved"])
    await expect(page.getByText(entry)).toBeVisible();
});

test("a fault in both versions needs a person, and is never shown as resolved", async ({ page }) => {
  await runScenario(page, "Fault in both versions");
  const outcome = page.getByRole("group", { name: "Outcome" });
  await expect(outcome).toContainText("Unresolved, needs a person");
  await expect(outcome).not.toContainText("Resolved");
  await expect(page.getByText("Recovery not verified, needs a person")).toBeVisible();
  await expect(page.getByText("Recovery verified")).toHaveCount(0);

  for (const name of ["Incidents", "Scenarios"]) {
    await openPage(page, name);
    const row = page.getByRole("row").filter({ has: page.getByRole("link", { name: /^Fault in both versions/ }) });
    await expect(row).toContainText("Unresolved, needs a person");
    await expect(row).not.toContainText("Resolved");
  }
});

for (const title of ["Hard fault", "Hung release", "Slow burn", "Flapping fault", "Transient spike", "Fault in both versions", "Unusual traffic, healthy service"])
  test(`the run page is readable: ${title}`, async ({ page }) => {
    await runScenario(page, title);
    expect(await overlappingText(page)).toEqual([]);
    expect(await clippedChartText(page)).toEqual([]);
    expect(await hiddenDots(page)).toEqual([]);
    expect(await sidewaysScroll(page)).toBe(0);
  });

test("a harmless change in traffic is not called a fault", async ({ page }) => {
  await runScenario(page, "Unusual traffic, healthy service");
  await expect(page.getByText("Fault starts")).toHaveCount(0);
  await expect(page.locator("svg").getByText("Unusual traffic")).toBeVisible();
});

test("the state strip shows the window that rolled back", async ({ page }) => {
  await runScenario(page, "Hard fault");
  const cells = page.getByRole("list", { name: "State after each window" }).getByRole("listitem");
  await expect(cells.filter({ hasText: "Rolling back" })).toHaveCount(1);
});

test("every page fits: no sideways scrolling, no overlapping text, every destination in view", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Run all scenarios" }).click();
  await expect(page.getByRole("link", { name: "Unusual traffic, healthy service" })).toBeVisible();
  for (const name of ["Scenarios", "Incidents", "Evaluation"]) {
    await openPage(page, name);
    if (name === "Evaluation") {
      await page.getByRole("button", { name: "Run evaluation" }).first().click();
      await expect(page.getByRole("cell", { name: /^Hard fault/ }).first()).toBeVisible();
    }
    expect(await sidewaysScroll(page), name).toBe(0);
    expect(await overlappingText(page), name).toEqual([]);
    for (const link of ["Scenarios", "Incidents", "Evaluation"])
      await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: link })).toBeInViewport({ ratio: 1 });
  }
});

test("Run buttons and outcomes are in view without scrolling sideways", async ({ page }) => {
  const width = page.viewportSize()!.width;
  await runScenario(page, "Healthy release");
  await openPage(page, "Scenarios");
  const inside = async (what: ReturnType<typeof page.locator>) => {
    const box = (await what.boundingBox())!;
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(width);
  };
  for (const button of await page.getByRole("button", { name: "Run", exact: true }).all()) await inside(button);
  await inside(page.getByRole("row").filter({ has: page.getByRole("link", { name: "Healthy release" }) }).getByText("No incident"));
});

test("the evaluation compares like with like and shows false alerts", async ({ page }) => {
  await page.goto("/evaluation");
  await page.getByRole("button", { name: "Run evaluation" }).first().click();
  const anomaly = page.getByRole("table", { name: /anomaly score/i });
  for (const head of ["First bad window", "First anomaly alert", "False alerts per run"]) await expect(anomaly.getByRole("columnheader", { name: head })).toBeAttached();
  await expect(anomaly.getByRole("row", { name: /^Hard fault/ })).toContainText("5.0 ± 0.0 s");
  await expect(page.getByRole("table").first()).not.toContainText("nomaly");
});

test("each page has one primary button", async ({ page }) => {
  for (const path of ["/", "/evaluation"]) {
    await page.goto(path);
    await expect(page.locator("main button.bg-accent")).toHaveCount(1);
  }
});

test("the seed box can be cleared and retyped, and refuses a bad seed", async ({ page }) => {
  await page.goto("/");
  const seed = page.getByRole("spinbutton", { name: "Seed" });
  const runAll = page.getByRole("button", { name: "Run all scenarios" });
  await expect(seed).toHaveValue("42");
  await seed.click();
  await seed.press("ControlOrMeta+a");
  await seed.press("Backspace");
  await expect(seed).toHaveValue("");
  await expect(runAll).toBeDisabled();
  await seed.pressSequentially("7");
  await expect(seed).toHaveValue("7");
  await expect(page).toHaveURL(/seed=7$/);
  await expect(runAll).toBeEnabled();
  await seed.fill("-1");
  await expect(page.getByText("whole number from 0")).toBeVisible();
  await expect(runAll).toBeDisabled();
});

test("the browser tab names this project", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveTitle(/Deployment Guardian/);
  await expect(page.locator('meta[name="description"]')).toHaveAttribute("content", /rolls? back/i);
  const icon = await page.locator('link[rel="icon"]').getAttribute("href");
  expect((await page.request.get(icon!)).ok()).toBe(true);
});
