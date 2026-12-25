import { expect, test } from "@playwright/test";

import { openPage, runScenario } from "./helpers";

/** `npm run screenshots` saves every screen at both widths. Set SCREENSHOT_DIR to put them somewhere else. */
const DIR = process.env.SCREENSHOT_DIR ?? "../docs/screenshots";

test("save every screen @screenshots", async ({ page }, info) => {
  const save = async (name: string) => {
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(() => window.scrollTo(0, 0)); // or the sticky top bar is drawn partway down
    await page.screenshot({ path: `${DIR}/${name}-${info.project.name}.png`, fullPage: true });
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
  await page.goto("/design");
  await save("design-system");
});
