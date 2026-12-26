import { expect, test, type Page } from "@playwright/test";

import { clippedChartText, faintText, headingProblems, openPage, overlappingText, playRelease, sidewaysScroll } from "./helpers";

/** These play recorded releases of the real guardian, faster (src/lib/recordings). */
const sentence = (page: Page) => page.getByRole("group", { name: "How it stands" });
const entry = (page: Page, text: string) => page.locator('[data-part="entry"]').filter({ hasText: text });
const ENDED = { timeout: 25_000 };

test("a broken release is caught, taken back and explained, and a question gets an answer", async ({ page }) => {
  test.setTimeout(30_000);
  await page.goto("/");
  await playRelease(page, "1.2");
  await expect(sentence(page)).toContainText("Render is starting 1.2. Visitors stay on 1.0.");
  await expect(page.locator('[data-edge="v2"]')).toHaveAttribute("data-active", "true", ENDED); // visitors got it
  await expect(page.locator('[data-node="v2"]')).toHaveAttribute("data-tone", "bad", ENDED);
  await expect(page.locator('[data-edge="v1"]')).toHaveAttribute("data-active", "true", ENDED); // and were sent back
  await expect(sentence(page)).toContainText("1.2 was taken back. 1.0 is serving again, and it was checked.", ENDED);
  await expect(page.locator('[data-node="v1"]')).toHaveAttribute("data-tone", "ok");

  const finding = entry(page, "The suspect is the change in book_page.py");
  await expect(finding).toContainText("Direct evidence");
  await finding.getByText("What this rests on").click();
  await expect(finding.getByText('subtitle = book["subtitle"].strip()')).toBeVisible();

  await page.getByRole("button", { name: "Why did only some books fail?" }).click();
  await expect(entry(page, "Why did only some books fail?")).toBeVisible();
  await expect(page.locator('[data-who="helper"]')).toHaveCount(2);
  await expect(page.locator('[data-who="helper"]').last()).toContainText("book_page.py");
  await expect(page.getByLabel("Ask about this release")).toHaveValue("");
});

test("a good release stays good, and nothing is blamed", async ({ page }) => {
  test.setTimeout(30_000);
  await page.goto("/");
  await playRelease(page, "1.1");
  await expect(sentence(page)).toContainText("1.1 stayed good for the whole watch", ENDED);
  await expect(page.getByText(/suspect is/)).toHaveCount(0);
});

test("a wrong key is refused at the key, and nothing starts", async ({ page }) => {
  await page.goto("/release?live=1");
  await page.getByLabel("Your key").fill("wrong");
  await page.getByLabel("Your key").press("Enter");
  await expect(page.getByRole("alert")).toHaveText("That is not the key of this guardian.");
  await expect(page.getByText("Choose a release")).toBeVisible();
  expect(page.url()).not.toContain("wrong");
});

test("the room is readable in every moment of a release", async ({ page }) => {
  test.setTimeout(40_000);
  await page.goto("/release");
  const look = async (when: string) => {
    expect(await sidewaysScroll(page), when).toBeLessThanOrEqual(0);
    expect(await overlappingText(page), when).toEqual([]);
    expect(await clippedChartText(page), when).toEqual([]);
    expect(await headingProblems(page), when).toEqual([]);
    expect(await faintText(page), when).toEqual([]);
  };
  await look("before it is woken");
  await page.getByRole("button", { name: "Try it live" }).click();
  await expect(page.getByText("Choose a release")).toBeVisible();
  await look("choosing");
  await playRelease(page, "1.2");
  const phases = [/starting 1\.2/, /measure what normal/, /had a bad check/, /went bad/, /was taken back/];
  for (const phase of phases) {
    await expect(sentence(page)).toContainText(phase, ENDED);
    await look(String(phase));
  }
  for (const opened of await page.locator('[data-part="entry"] summary').all()) await opened.click();
  await page.getByText("Every check, with what").click();
  await look("everything open");
  await page.getByRole("button", { name: "New release" }).click();
  await look("the next one");
  expect(await page.getByRole("button").evaluateAll((all) => all.filter((b) => b.className.includes("bg-accent ")).length)).toBe(1);
});

test("a release can be followed without seeing the page, and the focus is never lost", async ({ page }) => {
  test.setTimeout(30_000);
  await page.goto("/release?live=1");
  await page.evaluate(() => {
    const heard: string[] = [];
    Object.assign(window, { heard });
    new MutationObserver(() => heard.push(document.querySelector("[data-announcer]")!.textContent!)).observe(document.querySelector("[data-announcer]")!, { childList: true, subtree: true });
  });
  await page.getByRole("radio", { name: /1\.1/ }).focus();
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("radio", { name: /1\.2/ })).toBeChecked();
  await page.getByLabel("Your key").fill("any");
  await page.getByRole("button", { name: "Start release 1.2" }).press("Enter");
  await expect(page.getByText("Going on now")).toBeVisible();
  expect(await page.evaluate(() => document.activeElement?.tagName)).not.toBe("BODY");
  await expect(page.getByText("Taken back, recovered")).toBeVisible(ENDED);
  const heard = (await page.evaluate(() => (window as unknown as { heard: string[] }).heard)).join(" | ");
  for (const part of ["Visitors now get 1.2", "First bad check", "I sent all visitors back to 1.0", "Recovered.", "The suspect is"]) expect(heard).toContain(part);
  expect(heard).not.toContain("Under way");
});

test("the other pages say that they never touch a real system, and the room does not", async ({ page }) => {
  await page.goto("/");
  const banner = page.getByRole("complementary", { name: "About this demo" });
  await expect(banner).toContainText("Nothing here touches a real system");
  await openPage(page, "Release room");
  await expect(banner).toContainText("Real releases of a small demo shop");
});
