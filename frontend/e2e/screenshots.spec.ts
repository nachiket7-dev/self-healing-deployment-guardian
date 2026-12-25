import { expect, test } from "@playwright/test";

import { openPage, runScenario } from "./helpers";

/**
 * `npm run screenshots` saves every screen at both widths in docs/screenshots/all (not in Git), and the
 * README's pictures in docs/screenshots. Set SCREENSHOT_DIR to put them somewhere else.
 */
const DIR = process.env.SCREENSHOT_DIR ?? "../docs/screenshots";

test("save every screen @screenshots", async ({ page }, info) => {
  const save = async (name: string) => {
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(() => window.scrollTo(0, 0)); // or the sticky top bar is drawn partway down
    await page.screenshot({ path: `${DIR}/all/${name}-${info.project.name}.png`, fullPage: true });
  };
  for (const [title, name] of [["Hard fault", "run-resolved"], ["Fault in both versions", "run-unresolved"], ["Unusual traffic, healthy service", "run-unusual-traffic"], ["Flapping fault", "run-flapping"]]) {
    await runScenario(page, title);
    await save(name);
  }
  await page.goto("/");
  await page.getByRole("button", { name: "Run all scenarios" }).click();
  await expect(page.getByRole("link", { name: "Unusual traffic, healthy service" })).toBeVisible();
  await save("scenarios");
  await openPage(page, "Incidents");
  await expect(page.getByRole("table")).toBeVisible();
  await save("incidents");
  await openPage(page, "Evaluation");
  await page.getByRole("button", { name: "Run evaluation" }).first().click();
  await expect(page.getByRole("table")).toHaveCount(2);
  await save("evaluation");
  await openPage(page, "Tuning");
  await page.getByRole("spinbutton", { name: "Bad windows in a row" }).fill("2");
  await page.getByRole("button", { name: "Compare with the default" }).click();
  await expect(page.getByRole("table")).toBeVisible();
  await save("tuning");
  await page.goto("/design");
  await save("design-system");
});

test.describe("README pictures", () => {
  test.use({ deviceScaleFactor: 2 });
  test("save the README pictures @screenshots", async ({ page }, info) => {
    const phone = info.project.name === "phone";
    const save = async (name: string) => {
      await page.evaluate(() => document.fonts.ready);
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({ path: `${DIR}/${name}.png` });
    };
    if (!phone) await page.setViewportSize({ width: 1280, height: 940 });
    await runScenario(page, "Fault in both versions");
    await save(phone ? "phone" : "run-unresolved");
    if (phone) return;
    await runScenario(page, "Hard fault");
    await save("run-resolved");
    await page.goto("/evaluation");
    await page.getByRole("button", { name: "Run evaluation" }).first().click();
    await expect(page.getByRole("table")).toHaveCount(2);
    await save("evaluation");
  });
});
