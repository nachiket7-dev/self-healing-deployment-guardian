import { expect, test, type Page } from "@playwright/test";

import { faintText, headingProblems, openPage, repeatedNames, runScenario, startRelease, tabStops } from "./helpers";

/** What was said to a screen reader since the last call. */
async function listen(page: Page) {
  await page.evaluate(() => {
    const heard: string[] = [];
    Object.assign(window, { heard });
    new MutationObserver(() => {
      const text = document.querySelector("[data-announcer]")!.textContent!;
      if (text) heard.push(text);
    }).observe(document.querySelector("[data-announcer]")!, { childList: true, subtree: true, characterData: true });
  });
  return () => page.evaluate(() => (window as unknown as { heard: string[] }).heard.splice(0));
}
const focused = (page: Page) => page.locator(":focus");

const PAGES: Record<string, (page: Page) => Promise<void>> = {
  Scenarios: async (page) => openPage(page, "Scenarios"),
  Run: async (page) => {
    await page.getByRole("link", { name: /^Hard fault/ }).first().click();
    await page.getByText("All windows and the reasons").click();
  },
  Incidents: async (page) => openPage(page, "Incidents"),
  Evaluation: async (page) => {
    await openPage(page, "Evaluation");
    await page.getByRole("button", { name: "Run evaluation" }).first().click();
    await expect(page.getByRole("table").first()).toBeVisible();
  },
  Tuning: async (page) => {
    await openPage(page, "Tuning");
    await page.getByRole("button", { name: "Compare with the default" }).click();
    await expect(page.getByRole("table")).toBeVisible();
  },
  "Release room": async (page) => {
    await openPage(page, "Release room");
    await expect(page.getByRole("button", { name: "Replay" })).toBeVisible({ timeout: 25_000 }); // the recording is over
    await page.getByText("Why did only some books fail?").click();
  },
  "Live release": async (page) => {
    await startRelease(page, "1.2");
    await expect(page.getByRole("group", { name: "How it stands" }).getByText("Taken back, recovered")).toBeVisible({ timeout: 15_000 });
    await page.getByText("Every check, with what").click();
  },
};

test("on every page, each stop of the Tab key has a name and a whole, visible ring", async ({ page }) => {
  test.setTimeout(45_000);
  await runScenario(page, "Hard fault");
  await openPage(page, "Scenarios");
  await runScenario(page, "Hard fault", { stay: true }); // twice, so that two links could share a name
  await openPage(page, "Scenarios");
  const titles = new Set<string>();
  for (const [name, open] of Object.entries(PAGES)) {
    await open(page);
    const stops = await tabStops(page);
    expect(stops.length, name).toBeGreaterThan(6);
    expect(stops[0].name, name).toBe("Skip to the content");
    expect(stops.filter((s) => s.problem).map((s) => `${s.name || s.tag}: ${s.problem}`), name).toEqual([]);
    expect(await repeatedNames(page), name).toEqual([]);
    expect(await headingProblems(page), name).toEqual([]);
    expect(await faintText(page), name).toEqual([]);
    titles.add(await page.title());
    if (name === "Run") await openPage(page, "Scenarios");
  }
  expect(titles.size).toBe(6); // the live room is the release room too
  for (const title of titles) expect(title).toMatch(/.+, Deployment Guardian$/);
});

test("an incident can be run, replayed and paused without a mouse, and focus is never lost", async ({ page }) => {
  await page.goto("/lab");
  await page.keyboard.press("Tab");
  await expect(focused(page)).toHaveText("Skip to the content");
  await page.keyboard.press("Enter");
  await expect(focused(page)).toHaveRole("main");
  await page.keyboard.press("Tab");
  await expect(focused(page)).toHaveAccessibleName("Seed"); // the menu was skipped

  await page.getByRole("button", { name: "Run Hard fault", exact: true }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: "Hard fault" })).toBeVisible();
  await expect(focused(page)).toHaveRole("main");
  await expect(focused(page)).toHaveAccessibleName("Hard fault");
  expect(await page.evaluate(() => scrollY)).toBe(0); // a new page starts at its top

  const said = await listen(page);
  await page.keyboard.press("Tab"); // back to scenarios
  await page.keyboard.press("Tab");
  await expect(focused(page)).toHaveText("Replay");
  await page.keyboard.press("Space");
  await expect(focused(page)).toHaveText("Pause");
  await page.waitForTimeout(1000);
  await page.keyboard.press("Space");
  await expect(focused(page)).toHaveText("Continue");
  const slider = page.getByRole("slider", { name: "Show up to window", exact: true });
  const stopped = await slider.inputValue();
  await page.waitForTimeout(600);
  expect(await slider.inputValue()).toBe(stopped);

  await page.keyboard.press("Tab");
  await expect(slider).toBeFocused();
  for (let i = Number(stopped); i < 7; i++) await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Space");
  await page.waitForFunction(() => Number(document.querySelector<HTMLInputElement>('input[type=range]')!.value) >= 10); // looks at every frame
  await page.keyboard.press("Space");
  await expect(focused(page)).toHaveText("Continue");
  const heard = (await said()).join(" | ");
  expect(heard).toContain("Window 8. Fault injected (ground truth). Breach seen, watching");
  expect(heard).toContain("Window 10. Sustained breach, rolling back. Traffic switched back to v1");
  expect(heard).not.toContain("Window 9"); // only what happened, or a replay would talk over itself
});

test("a long job says when it starts and ends, and the button that started it keeps the focus", async ({ page }) => {
  await page.goto("/evaluation");
  const said = await listen(page);
  await page.getByRole("button", { name: "Run evaluation" }).last().focus(); // the one that disappears
  await page.keyboard.press("Enter");
  await expect(page.getByRole("table").first()).toBeVisible();
  await expect(focused(page)).toHaveAccessibleName("Results");
  expect((await said()).join(" | ")).toMatch(/Running the evaluation.*9 of 9 scenarios ended as they should in every run. 0 false rollbacks/);

  await page.getByRole("button", { name: "Run evaluation" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Run evaluation" })).toBeFocused();
  await expect.poll(async () => (await said()).join(" | ")).toContain("9 of 9"); // also when the answer is the same

  await openPage(page, "Tuning");
  await page.getByRole("button", { name: "Compare", exact: true }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("table")).toBeVisible();
  await expect(focused(page)).toHaveAccessibleName("Results");
  await page.getByRole("button", { name: "Back to the defaults" }).press("Enter");
  await expect(page.getByRole("button", { name: "Back to the defaults" })).toBeFocused();
});

test("the reasons behind a verdict are text, not only a tooltip", async ({ page }) => {
  await runScenario(page, "Hard fault");
  await page.getByText("All windows and the reasons").press("Enter");
  const row = page.getByRole("table").getByRole("row", { name: /^10 v2/ });
  await expect(row).toContainText("3 breaching windows in a row (limit 3).");
  expect(await headingProblems(page)).toEqual([]);
});

test("a page that does not exist has a heading and a way out", async ({ page }) => {
  await page.goto("/nowhere");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Page not found");
  await page.goto("/runs/999");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Run 999");
  await expect(page.getByRole("alert")).toBeVisible({ timeout: 12_000 });
  await expect(page.getByRole("link", { name: "Back to scenarios" })).toBeVisible();
});
