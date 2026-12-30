import { expect, test, type Page } from "@playwright/test";

import { answerTo, openPage, runScenario, startRelease } from "./helpers";

/**
 * `npm run screenshots` saves every screen at both widths in docs/screenshots/all (not in Git), and the
 * README's pictures in docs/screenshots. Set SCREENSHOT_DIR to put them somewhere else.
 */
const DIR = process.env.SCREENSHOT_DIR ?? "../docs/screenshots";

const stands = (page: Page) => page.getByRole("group", { name: "How it stands" });

test("save every screen @screenshots", async ({ page }, info) => {
  test.setTimeout(90_000);
  const save = async (name: string) => {
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(() => window.scrollTo(0, 0)); // or the sticky top bar is drawn partway down
    await page.mouse.move(0, 0);
    await page.screenshot({ path: `${DIR}/all/${name}-${info.project.name}.png`, fullPage: true });
  };
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "What was really wrong" })).toBeVisible({ timeout: 30_000 }); // the recording is over
  await save("release-recorded");
  await page.getByRole("button", { name: "Try it live" }).click();
  await page.getByRole("radio", { name: /1\.2/ }).check();
  await save("release-choose");
  await page.getByRole("button", { name: "Start release 1.2" }).click();
  await expect(stands(page).getByText("Taken back, recovered")).toBeVisible({ timeout: 20_000 });
  await save("release-room");
  await page.getByRole("button", { name: "New release" }).click();
  await page.getByRole("radio", { name: /1\.1/ }).check();
  await page.getByRole("button", { name: "Start release 1.1" }).click();
  await expect(page.getByRole("button", { name: "Keep 1.1" })).toBeVisible({ timeout: 20_000 });
  await save("release-keep");
  for (const [title, name] of [["Hard fault", "run-resolved"], ["Fault in both versions", "run-unresolved"], ["Unusual traffic, healthy service", "run-unusual-traffic"], ["Flapping fault", "run-flapping"]]) {
    await runScenario(page, title);
    await save(name);
  }
  await page.goto("/lab");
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
    const ready = async () => {
      await page.addStyleTag({ content: 'a[href="/design"] { display: none }' }); // only developers have that page
      await page.evaluate(() => document.fonts.ready);
    };
    /** From the top of the page down to the end of this panel, so that no picture stops halfway through one. */
    const save = async (name: string, panel: string) => {
      await ready();
      await page.mouse.move(0, 0); // or the button under the mouse looks pointed at
      const end = await page.locator("section").filter({ has: page.getByRole("heading", { name: panel }) }).last().evaluate((e) => e.getBoundingClientRect().bottom + scrollY);
      await page.setViewportSize({ width: 1280, height: Math.ceil(end) + 24 });
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.waitForTimeout(300); // the button fades back
      await page.screenshot({ path: `${DIR}/${name}.png` });
    };
    await runScenario(page, "Fault in both versions");
    if (phone) {
      await ready();
      const bar = await page.locator("header").first().evaluate((e) => e.getBoundingClientRect().height);
      await page.getByRole("heading", { name: "Traffic and state" }).evaluate((e, bar) => scrollBy(0, e.closest("section")!.getBoundingClientRect().top - bar - 12), bar);
      await page.screenshot({ path: `${DIR}/phone.png` });
      return;
    }
    await save("run-unresolved", "Traffic and state");
    await page.goto("/evaluation");
    await page.getByRole("button", { name: "Run evaluation" }).first().click();
    await expect(page.getByRole("table")).toHaveCount(2);
    await save("evaluation", "Results per scenario");
    await startRelease(page, "1.2");
    await expect(stands(page).getByText("Taken back, recovered")).toBeVisible({ timeout: 20_000 });
    await page.getByRole("button", { name: "What should I change in the code?" }).click();
    await expect(page.locator("main").getByText(answerTo("What should I change in the code?"))).toBeVisible();
    await save("release-room", "Ask about this release");
  });
});
