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
  await expect(sentence(page)).toContainText("1.2 was taken back. Visitors got 1.0 again, and it was checked.", ENDED);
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

test("a good release is kept when a person says so, and the next one begins from it", async ({ page }) => {
  test.setTimeout(40_000);
  await page.goto("/");
  await playRelease(page, "1.1");
  await expect(sentence(page)).toContainText("Do you want to keep it?", ENDED);
  await expect(page.getByText("Needs your answer")).toBeVisible();
  await page.getByRole("button", { name: "Keep 1.1" }).press("Enter");
  await expect(page.getByRole("button", { name: "Keep 1.1" })).toHaveCount(0);
  expect(await page.evaluate(() => document.activeElement?.tagName)).not.toBe("BODY");
  await expect(sentence(page)).toContainText("1.1 stayed good, and it was kept.", ENDED);
  await expect(page.locator('[data-node="v2"]')).toHaveAttribute("data-tone", "ok");
  await expect(page.getByText(/suspect is/)).toHaveCount(0);
  await page.getByRole("button", { name: "New release" }).click();
  await expect(page.getByRole("heading", { name: "Bookshop, visitors get 1.1" })).toBeVisible();
});

test("a wrong key is refused at the key, and nothing starts", async ({ page }) => {
  await page.goto("/release?live=1");
  await page.getByLabel("Your key").fill("wrong");
  await page.getByLabel("Your key").press("Enter");
  await expect(page.getByRole("alert")).toHaveText("That is not the key of this guardian.");
  await expect(page.getByText("Choose a release")).toBeVisible();
  expect(page.url()).not.toContain("wrong");
});

test("a key can be typed by hand wherever the page asks for it", async ({ page }) => {
  test.setTimeout(30_000);
  await page.goto("/");
  await playRelease(page, "1.3");
  await expect(sentence(page)).toContainText("1.3 never reached a visitor.", ENDED);
  await openPage(page, "Incidents"); // the page forgets the key when it is left
  await openPage(page, "Release room");
  await page.getByRole("button", { name: "Try it live" }).click();
  const key = page.getByLabel("Your key");
  await key.pressSequentially("wrong");
  await page.getByRole("button", { name: "Why did it not start?" }).click();
  await expect(page.getByRole("alert")).toHaveText("That is not the key of this guardian.");
  await key.fill("");
  await key.pressSequentially("my key");
  await expect(key).toHaveValue("my key");
  await page.getByRole("button", { name: "Why did it not start?" }).click();
  await expect(entry(page, "The app did not start because checkout.py")).toBeVisible();
  await expect(key).toHaveCount(0); // now the page knows it
});

const readable = (page: Page) => async (when: string) => {
  expect(await sidewaysScroll(page), when).toBeLessThanOrEqual(0);
  expect(await overlappingText(page), when).toEqual([]);
  expect(await clippedChartText(page), when).toEqual([]);
  expect(await headingProblems(page), when).toEqual([]);
  expect(await faintText(page), when).toEqual([]);
  expect(await page.getByRole("button").evaluateAll((all) => all.filter((b) => b.className.includes("bg-accent ")).length), when).toBeLessThanOrEqual(1);
};

test("a release from the past opens at its top, and there is a way back", async ({ page }) => {
  test.setTimeout(40_000);
  const look = readable(page);
  await page.goto("/");
  await playRelease(page, "1.3");
  await expect(sentence(page)).toContainText("1.3 never reached a visitor.", ENDED);
  await expect(page.getByText("It ended before the first check, so there is nothing to compare.")).toBeVisible();
  await look("never served");
  await page.getByRole("button", { name: "New release" }).click();
  await page.getByRole("radio", { name: /1\.1/ }).check();
  await page.getByRole("button", { name: "Start release 1.1" }).click();
  await expect(page.getByRole("button", { name: "Keep 1.1" })).toBeVisible(ENDED);
  await look("a question to a person");
  await page.getByRole("link", { name: /^1\.3/ }).click();
  await expect(sentence(page)).toContainText("1.3 never reached a visitor.");
  expect(await page.evaluate(() => [scrollY, document.activeElement?.tagName])).toEqual([0, "MAIN"]);
  await expect(page.getByLabel("Ask about this release")).toHaveCount(0);
  await expect(page.locator("[data-announcer]")).toContainText("Release 1.3, a discount code after buying. 1.3 never reached a visitor.");
  await look("a release from the past");
  await page.getByRole("button", { name: "Back to the last release" }).press("Enter");
  await expect(page.getByRole("button", { name: "Keep 1.1" })).toBeVisible(); // it is still waiting
  await page.getByRole("button", { name: "Go back to 1.0" }).click();
  await expect(page.getByRole("alert")).toHaveText("This is a recording, and in it 1.1 was kept. Sample mode can only show that.");
});

test("the room is readable in every moment of a release", async ({ page }) => {
  test.setTimeout(40_000);
  const look = readable(page);
  await page.goto("/release");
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
  await expect(sentence(page).getByText("Taken back, recovered")).toBeVisible(ENDED);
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
