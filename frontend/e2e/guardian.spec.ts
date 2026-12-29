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

for (const title of ["Hard fault", "Hung release", "Slow burn", "Flapping fault", "Transient spike", "Longer blip", "Fault in both versions", "Unusual traffic, healthy service"])
  test(`the run page is readable: ${title}`, async ({ page }) => {
    await runScenario(page, title);
    expect(await overlappingText(page)).toEqual([]);
    expect(await clippedChartText(page)).toEqual([]);
    expect(await hiddenDots(page)).toEqual([]);
    expect(await sidewaysScroll(page)).toBe(0);
  });

test("the run page is readable in a small window on a computer", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "a phone has its own layout");
  for (const width of [1024, 1200, 1279]) {
    await page.setViewportSize({ width, height: 800 });
    await runScenario(page, "Hard fault");
    expect(await overlappingText(page), `${width}`).toEqual([]);
    expect(await clippedChartText(page), `${width}`).toEqual([]);
    expect(await sidewaysScroll(page), `${width}`).toBe(0);
    // Side by side is not on top of each other, but "v1v1v1" cannot be read either.
    const gaps = await page.locator('[data-part="cell"]').evaluateAll((cells) => {
      const names = cells.map((c) => c.querySelector(":scope > div > div")!).filter((n) => n.checkVisibility({ visibilityProperty: true }));
      const boxes = names.map((n) => { const r = document.createRange(); r.selectNodeContents(n); return r.getBoundingClientRect(); });
      return boxes.slice(1).map((b, i) => b.left - boxes[i].right);
    });
    expect(gaps.length, `${width}`).toBeGreaterThan(0);
    expect(Math.min(...gaps), `${width}`).toBeGreaterThan(3);
  }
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

test("the traffic diagram switches from v2 to v1 at the rollback, and says so in words", async ({ page }) => {
  await runScenario(page, "Hard fault");
  const diagram = page.getByRole("figure").filter({ has: page.getByRole("img", { name: "Where the traffic goes" }) });
  const slider = page.getByRole("slider");
  for (const [window, version, tone, words] of [
    [6, "v2", "cool", "Within the limits"],
    [10, "v2", "bad", "the router switches back to v1"],
    [11, "v1", "cool", "counts towards verifying"],
    [29, "v1", "ok", "after recovery was verified"],
  ] as const) {
    await slider.fill(String(window));
    await expect(diagram.locator('[data-edge][data-active="true"]')).toHaveAttribute("data-edge", version);
    await expect(diagram.locator(`[data-node="${version}"]`)).toHaveAttribute("data-tone", tone);
    await expect(diagram).toContainText(`Window ${window}:`);
    await expect(diagram).toContainText(words);
    await expect(slider).toHaveAttribute("aria-valuetext", new RegExp(words)); // what a screen reader hears
    expect(await overlappingText(page), `window ${window}`).toEqual([]);
    expect(await clippedChartText(page), `window ${window}`).toEqual([]);
  }
  // The line to a version must stay long enough to see which way it goes.
  for (const v of ["v1", "v2"]) expect(await diagram.locator(`[data-edge="${v}"] path`).first().evaluate((p: SVGPathElement) => p.getTotalLength())).toBeGreaterThan(40);
});

test("the dots move during a replay and stand still after it", async ({ page }) => {
  await runScenario(page, "Transient spike");
  const dots = page.locator("[data-dots]").first();
  const moved = async () => {
    const at = () => dots.evaluate((e) => getComputedStyle(e).strokeDashoffset);
    const before = await at();
    await page.waitForTimeout(100);
    return before !== (await at());
  };
  expect(await moved()).toBe(false);
  await page.getByRole("button", { name: "Replay" }).click();
  await expect(page.getByRole("img", { name: "Where the traffic goes" })).toBeVisible();
  expect(await moved()).toBe(true);
  await page.getByRole("slider").fill("20"); // taking over the slider stops the replay
  await expect.poll(moved).toBe(false); // a busy browser needs a frame or two to stop them
});

test("with reduced motion there are no dots, and the line is thicker", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await runScenario(page, "Hard fault");
  await expect(page.locator("[data-dots]").first()).toBeHidden();
  const line = page.locator('[data-edge="v1"] g path').first();
  expect(await line.evaluate((e) => getComputedStyle(e).strokeWidth)).toBe("4px");
});

test("pointing at a chart marks that window on the whole page, and nothing jumps", async ({ page, isMobile }) => {
  await runScenario(page, "Hard fault");
  const chart = page.getByRole("img", { name: "p95 latency by window" });
  const readouts = page.locator('[data-part="readout"]');
  const height = () => page.evaluate(() => document.documentElement.scrollHeight);
  await chart.scrollIntoViewIfNeeded();
  const before = await height();
  const box = (await chart.boundingBox())!;
  const spot = (window: number) => ({ x: 64 + (window / 29) * (box.width - 76), y: box.height - 90 });
  const point = (window: number) => (isMobile ? chart.tap({ position: spot(window) }) : chart.hover({ position: spot(window) }));

  for (const window of [0, 9, 10, 29]) {
    await point(window);
    for (const readout of await readouts.all()) await expect(readout).toContainText(`Window ${window}`);
    await expect(page.locator('[data-part="cell"][data-focus="true"]')).toHaveAttribute("data-window", String(window));
    await expect(page.locator('[data-part="crosshair"]')).toHaveCount(3);
    await expect(page.getByRole("figure").first()).toContainText(`Window ${window}:`);
    expect(await overlappingText(page), `window ${window}`).toEqual([]);
    expect(await clippedChartText(page), `window ${window}`).toEqual([]);
    expect(await sidewaysScroll(page)).toBe(0);
  }
  await point(10);
  await expect(readouts.first()).toContainText("962 ms Breach");
  await expect(page.locator('[data-part="event"][data-focus="true"]')).toHaveCount(2); // the decision, and the switch
  expect(await height()).toBe(before);
  if (!isMobile) {
    await page.getByRole("heading", { level: 1 }).hover();
    await expect(page.locator('[data-part="crosshair"]')).toHaveCount(0);
  }
});

test("the arrow keys move the marked window", async ({ page }) => {
  await runScenario(page, "Hard fault");
  const slider = page.getByRole("slider");
  await slider.focus();
  for (let i = 0; i < 19; i++) await page.keyboard.press("ArrowLeft");
  await expect(slider).toHaveValue("10");
  await expect(page.locator('[data-part="readout"]').first()).toContainText("Window 10");
  await page.keyboard.press("ArrowRight");
  await expect(page.locator('[data-part="cell"][data-focus="true"]')).toHaveAttribute("data-window", "11");
  // A mouse that only lies on the page must not take the marker, although timeline entries move under it.
  await page.getByText("Breach seen, watching").hover();
  for (let window = 11; window > 3; window--) {
    await page.keyboard.press("ArrowLeft");
    await expect(page.locator('[data-part="cell"][data-focus="true"]')).toHaveAttribute("data-window", String(window - 1));
  }
});

test("every page fits: no sideways scrolling, no overlapping text, every destination in view", async ({ page }) => {
  test.setTimeout(30_000);
  await page.goto("/lab");
  await page.getByRole("button", { name: "Run all scenarios" }).click();
  await expect(page.getByRole("link", { name: "Unusual traffic, healthy service" })).toBeVisible({ timeout: 15_000 }); // the last of them
  const all = ["Release room", "Scenarios", "Incidents", "Evaluation", "Tuning"];
  for (const name of all) {
    await openPage(page, name);
    if (name === "Evaluation") {
      await page.getByRole("button", { name: "Run evaluation" }).first().click();
      await expect(page.getByRole("rowheader", { name: /^Hard fault/ }).first()).toBeVisible();
    }
    if (name === "Tuning") {
      await page.getByRole("button", { name: "Compare with the default" }).click();
      await expect(page.getByRole("img", { name: /good releases rolled back/ })).toBeVisible();
      expect(await clippedChartText(page), name).toEqual([]);
    }
    expect(await sidewaysScroll(page), name).toBe(0);
    expect(await overlappingText(page), name).toEqual([]);
    await page.evaluate(() => scrollTo(0, 0)); // the Lab's own menu goes along with the page, only the top bar stays
    const menus = [["Main", "Release room"], ["Main", "Lab"], ...(name === "Release room" ? [] : all.slice(1).map((link) => ["Lab", link]))];
    for (const [menu, link] of menus) await expect(page.getByRole("navigation", { name: menu, exact: true }).getByRole("link", { name: link })).toBeInViewport({ ratio: 1 });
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
  for (const button of await page.getByRole("button", { name: /^Run (?!all)/ }).all()) await inside(button);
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
  for (const path of ["/", "/evaluation", "/tuning"]) {
    await page.goto(path);
    await expect(page.locator("main button.bg-accent")).toHaveCount(1);
  }
});

test("a live run is watched from start to verified recovery, without a reload", async ({ page }) => {
  await page.goto("/lab");
  await page.getByRole("row", { name: /^Hard fault/ }).getByRole("button", { name: "Run live" }).click();
  const outcome = page.getByRole("group", { name: "Outcome" });
  await expect(outcome).toContainText("Running");
  await expect(outcome).not.toContainText("Resolved");
  await expect(page.getByRole("button", { name: "Replay" })).toHaveCount(0);
  await expect(page.getByText("A live run at 5x speed")).toBeVisible();
  const strip = page.getByRole("list", { name: "State after each window" });
  await expect(strip.locator('[title^="Window "]')).toHaveCount(30); // drawn from the start, and filled in as windows arrive
  await expect(strip).toContainText("not reached yet");
  expect(await sidewaysScroll(page)).toBe(0);

  await openPage(page, "Scenarios"); // only one at a time, and a way back to it
  await expect(page.getByRole("row", { name: /^Hard fault/ }).first().getByRole("button", { name: "Run live" })).toBeDisabled();
  await page.getByRole("link", { name: "Watch it" }).click();

  await expect(outcome).toContainText("Resolved", { timeout: 15_000 });
  await expect(page.getByText("Recovery verified, incident resolved")).toBeVisible();
  await expect(page.getByText("Fault start to confirmed breach. 15 s at normal speed")).toBeVisible();
  await expect(page.getByText(/^Rollback to verified recovery\. \d+ s at normal speed/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Replay" })).toBeEnabled();
  await expect(strip).not.toContainText("not reached yet");
  expect(await overlappingText(page)).toEqual([]);
  expect(await clippedChartText(page)).toEqual([]);
  await openPage(page, "Scenarios");
  await expect(page.getByRole("row").filter({ has: page.getByRole("link", { name: "Hard fault" }) })).toContainText("live at 5x speed");
});

test("the page is readable all the way through a live run", async ({ page }) => {
  await page.goto("/lab");
  await page.getByRole("row", { name: /^Fault in both versions/ }).getByRole("button", { name: "Run live" }).click();
  const outcome = page.getByRole("group", { name: "Outcome" });
  for (let i = 0; i < 20 && !(await outcome.innerText()).includes("Unresolved"); i++) {
    expect(await overlappingText(page)).toEqual([]);
    expect(await clippedChartText(page)).toEqual([]);
    expect(await sidewaysScroll(page)).toBe(0);
    await page.waitForTimeout(400);
  }
  await expect(outcome).toContainText("Unresolved, needs a person");
});

test("the seed box can be cleared and retyped, and refuses a bad seed", async ({ page }) => {
  await page.goto("/lab");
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

test("a quicker rollback rule shows what it costs, and lives in the URL", async ({ page }) => {
  await page.goto("/tuning");
  await page.getByRole("spinbutton", { name: "Bad windows in a row" }).fill("2");
  await expect(page).toHaveURL(/breach_windows=2/);
  await page.getByRole("spinbutton", { name: "Bad windows in a row" }).press("Enter");
  await expect(page.getByRole("status").filter({ hasText: "5.0 s sooner" })).toContainText("20 of 80 runs that should not roll back did, against 0 by default");
  const blip = page.getByRole("row", { name: /^Longer blip/ });
  await expect(blip).toContainText("0 of 20");
  await expect(blip).toContainText("default 20 of 20");
  await page.reload(); // the link alone brings the settings back
  await expect(page.getByRole("spinbutton", { name: "Bad windows in a row" })).toHaveValue("2");
  await page.getByRole("button", { name: "Back to the defaults" }).click();
  await expect(page.getByRole("spinbutton", { name: "Bad windows in a row" })).toHaveValue("3");
  await expect(page).not.toHaveURL(/breach_windows/);
});

test("the trade-off chart is readable for every fault", async ({ page }) => {
  await page.goto("/tuning?breach_windows=2");
  await page.getByRole("button", { name: "Compare with the default" }).click();
  const fault = page.getByRole("combobox", { name: "Fault" });
  for (const name of ["Hard fault", "Slow burn", "Flapping fault", "Fault in both versions"]) {
    await fault.selectOption(name);
    await expect(page.getByRole("img", { name: new RegExp(`^${name}`) })).toBeVisible();
    expect(await overlappingText(page), name).toEqual([]);
    expect(await clippedChartText(page), name).toEqual([]);
  }
});

test("a refused setting says why, and an old result says it is out of date", async ({ page }) => {
  await page.goto("/tuning");
  const compare = page.getByRole("button", { name: "Compare with the default" });
  await compare.click();
  await expect(page.getByRole("main").getByText("These are the default settings")).toBeVisible();
  const bad = page.getByRole("spinbutton", { name: "Bad windows in a row" });
  await bad.fill("2");
  await expect(page.getByText("Run again to update it")).toBeVisible();
  await bad.fill("");
  await expect(bad).toHaveValue("");
  await expect(page.getByRole("alert")).toHaveText("Use a whole number from 1 to 10.");
  await expect(compare).toBeDisabled();
  await bad.fill("8"); // mock mode has no stored result for this, and must not make one up
  await compare.click();
  await expect(page.getByRole("alert")).toContainText("Mock mode only has stored results");
});

test("the browser tab names this project", async ({ page }) => {
  await page.goto("/lab");
  await expect(page).toHaveTitle(/Deployment Guardian/);
  await expect(page.locator('meta[name="description"]')).toHaveAttribute("content", /rolls? back/i);
  const icon = await page.locator('link[rel="icon"]').getAttribute("href");
  expect((await page.request.get(icon!)).ok()).toBe(true);
});
