import { expect, test, type Locator, type Page } from "@playwright/test";

import { answerTo, chooseRelease, clippedChartText, faintText, headingProblems, openPage, overlappingText, sidewaysScroll, startRelease } from "./helpers";

/** These play recorded releases of the real guardian, faster (src/lib/recordings). */
const sentence = (page: Page) => page.getByRole("group", { name: "How it stands" });
const entry = (page: Page, text: string) => page.locator('[data-part="entry"]').filter({ hasText: text });
const panel = (page: Page, name: string) => page.locator("section").filter({ has: page.getByRole("heading", { level: 2, name }) }).last();
const primaries = (page: Page) => page.getByRole("button").evaluateAll((all) => all.filter((b) => b.className.includes("bg-accent ")).length);
const ENDED = { timeout: 25_000 };

/** Nothing is cut off, covered, too faint or out of order. */
async function readable(page: Page, when: string) {
  expect(await sidewaysScroll(page), when).toBeLessThanOrEqual(0);
  expect(await overlappingText(page), when).toEqual([]);
  expect(await clippedChartText(page), when).toEqual([]);
  expect(await headingProblems(page), when).toEqual([]);
  expect(await faintText(page), when).toEqual([]);
  expect(await primaries(page), when).toBeLessThanOrEqual(1);
}

/** Everything said to a screen reader from now on. */
async function listen(page: Page) {
  await page.evaluate(() => {
    const heard: string[] = [];
    Object.assign(window, { heard });
    new MutationObserver(() => heard.push(document.querySelector("[data-announcer]")!.textContent!)).observe(document.querySelector("[data-announcer]")!, { childList: true, subtree: true });
  });
  return () => page.evaluate(() => (window as unknown as { heard: string[] }).heard.join(" | "));
}

/** Some moments last less than a second, and on a slow computer a test would miss them. So the page's time stands still, */
const holdTime = (page: Page) => page.clock.pauseAt(Date.now() + 10_000); // it can only go forward
/** and goes on, a little at a time, until this is said about the release, or until this is there. */
const until = (page: Page, what: string | Locator) =>
  expect(async () => {
    await page.clock.runFor(100);
    if (typeof what === "string") await expect(sentence(page)).toContainText(what, { timeout: 1 });
    else await expect(what).toBeVisible({ timeout: 1 });
  }).toPass({ intervals: [0], ...ENDED });

test("the first page plays a real release by itself, and says at its end what was really wrong", async ({ page }) => {
  test.setTimeout(30_000);
  await page.clock.install();
  await holdTime(page);
  await page.goto("/");
  await until(page, "Render is starting 1.2. Visitors stay on 1.0.");
  await expect(sentence(page)).toContainText("Recorded");
  await readable(page, "at the beginning");
  expect(await primaries(page)).toBe(1); // Try it live
  await until(page, "Visitors get 1.2.");
  await expect(page.locator('[data-edge="v2"]')).toHaveAttribute("data-active", "true");
  await expect(page.getByText("What was really wrong")).toHaveCount(0);
  await until(page, "Taken back, recovered");
  await expect(page.locator('[data-edge="v1"]')).toHaveAttribute("data-active", "true");
  await expect(entry(page, "My suggestion: release 1.2 again without the change in book_page.py.")).toBeVisible();
  await until(page, page.getByRole("button", { name: "Replay" }));
  await expect(entry(page, "Yes, release 1.2 again without the change in book_page.py.")).toContainText("A person");
  const truth = panel(page, "What was really wrong");
  await expect(truth).toContainText("Four of the twelve books have no subtitle.");
  await expect(truth.getByText("Right", { exact: true })).toHaveCount(3); // the guardian, the rules, and whom the helper blamed
  const asked = panel(page, "Questions about this release");
  for (const question of ["Why did only some books fail?", "What should I change in the code?"]) {
    await asked.getByText(question).click();
    await expect(asked).toContainText(answerTo(question));
  }
  await expect(asked.locator('[data-part="edits"]')).toContainText("Nobody has tried this change");
  for (const opened of await page.locator('[data-part="entry"] summary').all()) if (await opened.isVisible()) await opened.click();
  await page.getByText("Every check, with what").click();
  await readable(page, "at the end, with everything open");
});

test("a recording can be stopped, moved and changed with the keyboard, and the focus stays", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Pause" }).press("Space");
  const slider = page.getByRole("slider", { name: "Time" });
  await slider.press("End");
  await expect(sentence(page)).toContainText("Taken back, recovered");
  await slider.press("Home");
  await expect(sentence(page)).toContainText("Visitors stay on 1.0.");
  await expect(slider).toHaveAttribute("aria-valuetext", /^0:00\. .*1\.2/);
  await page.waitForTimeout(1200);
  await expect(slider).toHaveValue("0"); // it stays where it was put
  await expect(sentence(page)).toContainText("Visitors stay on 1.0.");
  const choose = page.getByRole("combobox", { name: "Recording" });
  await choose.focus();
  await choose.selectOption("1.3");
  await expect(sentence(page)).toContainText("Release 1.3");
  await expect(choose).toBeFocused();
  await expect(page).toHaveURL(/\?recorded=1\.3$/);
  await expect(sentence(page)).toContainText("Never served", { timeout: 12_000 });
  await readable(page, "a release that never started");
});

test("the first page also has the release that a yes led to, and the two lead to each other", async ({ page }) => {
  test.setTimeout(30_000);
  const slider = page.getByRole("slider", { name: "Time" });
  await page.goto("/");
  await slider.press("End");
  await expect(entry(page, "My suggestion: release 1.2 again without the change in book_page.py.")).toBeVisible();
  await expect(page.getByText("and that is what was done.")).toBeInViewport();
  await readable(page, "where it leads on");
  await page.getByRole("link", { name: "Open release 1.2a" }).first().press("Enter");
  await expect(sentence(page)).toContainText("Release 1.2a, 1.2 without the change in book_page.py");
  expect(await page.evaluate(() => [scrollY, document.activeElement?.tagName])).toEqual([0, "MAIN"]);
  await expect(page.getByRole("combobox", { name: "Recording" })).toHaveValue("1.2a");
  await readable(page, "the one that followed");
  await slider.press("End");
  await expect(sentence(page)).toContainText("1.2a stayed good, and it was kept.");
  await expect(panel(page, "What was really wrong")).toContainText("The change in book_page.py is what broke 1.2");
  await readable(page, "the one that followed, at its end");
  await page.getByRole("link", { name: "Open release 1.2", exact: true }).press("Enter");
  await expect(sentence(page)).toContainText("Release 1.2, subtitles on the book page");
  await page.goBack();
  await expect(sentence(page)).toContainText("Release 1.2a");
});

test("somebody who asked for less motion sees the end of the recording at once, and nothing moves", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Replay" })).toBeVisible();
  await expect(sentence(page)).toContainText("Taken back, recovered");
  await page.getByRole("button", { name: "Replay" }).click(); // it may still be watched step by step
  await expect(sentence(page)).toContainText("Render is starting 1.2.");
  await expect(page.locator("[data-dots]").first()).toBeHidden();
});

test("a broken release is caught, taken back and explained, and a question gets an answer", async ({ page }) => {
  test.setTimeout(30_000);
  await page.clock.install();
  await page.goto("/");
  const start = await chooseRelease(page, "1.2");
  await holdTime(page);
  await start.click();
  await until(page, "Render is starting 1.2. Visitors stay on 1.0.");
  await until(page, "Visitors get 1.2.");
  await expect(page.locator('[data-edge="v2"]')).toHaveAttribute("data-active", "true");
  await until(page, "1.2 had a bad check.");
  await expect(page.locator('[data-node="v2"]')).toHaveAttribute("data-tone", "bad");
  await until(page, "1.2 went bad. Everyone is back on 1.0");
  await expect(page.locator('[data-edge="v1"]')).toHaveAttribute("data-active", "true");
  await until(page, "1.2 was taken back. Visitors got 1.0 again, and it was checked.");
  await expect(page.locator('[data-node="v1"]')).toHaveAttribute("data-tone", "ok");

  const finding = entry(page, "The suspect is the change in book_page.py");
  await expect(finding).toContainText("Indirect evidence");
  await finding.getByText("What this rests on").click();
  await expect(finding.getByText(/^\+\s*subtitle = book\["subtitle"\]\.strip\(\)$/)).toBeVisible();
  await expect(panel(page, "What was really wrong")).toContainText("Named book_page.py.");

  const ask = panel(page, "Ask about this release");
  const byTheHelper = panel(page, "What happened").locator('[data-who="helper"]');
  await expect(byTheHelper).toHaveCount(2); // what it made of it, and what it suggests
  await ask.getByRole("button", { name: "Why did only some books fail?" }).click();
  await page.clock.runFor(100); // an answer takes longer
  await expect(ask.locator('[data-who="you"]')).toContainText("Why did only some books fail?");
  await expect(ask.locator('[data-who="helper"]')).toContainText("I am reading the record.");
  await page.clock.resume();
  await expect(ask.locator('[data-who="helper"]')).toContainText("book_page.py");
  await expect(byTheHelper).toHaveCount(2); // the answer is not for everybody
  await ask.getByLabel("Your question").fill("What is the weather like?");
  await ask.getByRole("button", { name: "Ask" }).click();
  await expect(ask.getByRole("alert")).toContainText("Sample mode only has the answers that were recorded.");
  await expect(ask.getByLabel("Your question")).toHaveValue("What is the weather like?");
});

test("a good release is kept when the one who started it says so, and the next one begins from it", async ({ page }) => {
  test.setTimeout(40_000);
  await page.goto("/");
  await startRelease(page, "1.1");
  await expect(sentence(page)).toContainText("Do you want to keep it?", ENDED);
  await expect(page.getByText("Needs your answer")).toBeVisible();
  await page.getByRole("button", { name: "Keep 1.1" }).press("Enter");
  await expect(page.getByRole("button", { name: "Keep 1.1" })).toHaveCount(0);
  expect(await page.evaluate(() => document.activeElement?.tagName)).not.toBe("BODY");
  await expect(sentence(page)).toContainText("1.1 stayed good, and it was kept.", ENDED);
  await expect(page.locator('[data-node="v2"]')).toHaveAttribute("data-tone", "ok");
  await expect(page.getByText(/suspect is/)).toHaveCount(0);
  await expect(panel(page, "What was really wrong")).toContainText("Nothing was wrong with it.");
  await page.getByRole("button", { name: "New release" }).click();
  await expect(page.getByRole("heading", { name: "Bookshop, visitors get 1.1" })).toBeVisible();
});

test("what was suggested is one press away, and everything that was decided is written down", async ({ page }) => {
  test.setTimeout(60_000);
  await page.goto("/");
  await startRelease(page, "1.2");
  const next = page.getByRole("group", { name: "What to do next" });
  await expect(next.getByRole("button")).toHaveText(["Release 1.2a", "Stay on 1.0"], ENDED);
  await page.getByText("What will happen if you release 1.2a").click();
  await expect(page.getByText("I start 1.2a beside 1.0")).toBeVisible();
  await readable(page, "a suggestion");
  await next.getByRole("button", { name: "Release 1.2a" }).press("Enter");
  await expect(page.getByRole("heading", { name: "Release 1.2a, 1.2 without the change in book_page.py" })).toBeVisible();
  expect(await page.evaluate(() => [scrollY, document.activeElement?.tagName])).toEqual([0, "MAIN"]);
  await expect(sentence(page)).toContainText("Do you want to keep it?", ENDED);
  await page.getByRole("button", { name: "Keep 1.2a" }).click();
  await expect(sentence(page)).toContainText("1.2a stayed good, and it was kept.", ENDED);
  await expect(next).toHaveCount(0); // it is where it should be
  await expect(panel(page, "What was really wrong")).toContainText("The change in book_page.py is what broke 1.2");
  const steps = panel(page, "Who decided what").locator('[data-part="decided"]');
  await expect(steps).toHaveCount(3);
  await expect(steps.first()).toContainText(/^You.*Release 1\.2a.*suggestion after release 1\.2/);
  await expect(steps.nth(1)).toContainText(/^Guardian.*Send visitors to 1\.2a/);
  await expect(steps.last()).toContainText(/^You.*Keep 1\.2a/);
  await readable(page, "the release that followed");

  await page.getByRole("link", { name: "Open release 1.2", exact: true }).click();
  await expect(sentence(page)).toContainText("1.2 was taken back.");
  await expect(next).toHaveCount(0); // it counts once
  await expect(steps.last()).toContainText(/^You.*Release 1\.2 again without the change in book_page\.py.*As the AI suggested\./);
  await readable(page, "the release before");
  await page.getByRole("link", { name: "Open release 1.2a" }).click();
  await expect(sentence(page)).toContainText("1.2a stayed good, and it was kept.");
});

test("a suggestion can be declined, and then nothing happens", async ({ page }) => {
  test.setTimeout(30_000);
  await page.goto("/");
  await startRelease(page, "1.3");
  const next = page.getByRole("group", { name: "What to do next" });
  await expect(next).toBeVisible(ENDED);
  await next.getByRole("button", { name: "Stay on 1.0" }).press("Enter");
  await expect(next).toHaveCount(0);
  expect(await page.evaluate(() => document.activeElement?.tagName)).not.toBe("BODY");
  await expect(panel(page, "Who decided what").locator('[data-part="decided"]').last()).toContainText(/^You.*Stay on 1\.0/);
  await expect(page.getByRole("heading", { name: "Bookshop, visitors get 1.0" })).toBeVisible();
  expect(await primaries(page)).toBe(1); // New release
});

test("the live room can be left again, with the link and with the Back button of the browser", async ({ page }) => {
  await page.goto("/?recorded=1.4");
  await page.getByRole("button", { name: "Try it live" }).click();
  await expect(page.getByRole("radio", { name: /1\.4/ })).toBeChecked(); // the one that was just on the page
  expect(await page.evaluate(() => document.activeElement?.tagName)).toBe("MAIN");
  await page.getByRole("link", { name: "Watch a recording" }).click();
  await expect(sentence(page)).toContainText("Release 1.4");
  await page.goBack();
  await expect(page.getByText("Choose a release")).toBeVisible();
  await page.goBack();
  await expect(sentence(page)).toContainText("Release 1.4");
  await expect(page.getByRole("button", { name: "Try it live" })).toBeVisible();
});

test("a release from the past opens at its top, while another one is going on", async ({ page }) => {
  test.setTimeout(40_000);
  await page.goto("/");
  await startRelease(page, "1.3");
  await expect(sentence(page)).toContainText("1.3 never reached a visitor.", ENDED);
  await expect(page.getByText("It ended before the first check, so there is nothing to compare.")).toBeVisible();
  await readable(page, "never served");
  await page.getByRole("button", { name: "New release" }).click();
  await page.getByRole("radio", { name: /1\.1/ }).check();
  await page.getByRole("button", { name: "Start release 1.1" }).click();
  await expect(page.getByRole("button", { name: "Keep 1.1" })).toBeVisible(ENDED);
  await readable(page, "a question to a person");
  await page.getByRole("link", { name: /^1\.3/ }).click();
  await expect(sentence(page)).toContainText("1.3 never reached a visitor.");
  expect(await page.evaluate(() => [scrollY, document.activeElement?.tagName])).toEqual([0, "MAIN"]);
  await expect(page.getByLabel("Your question")).toBeVisible();
  await expect(page.locator("[data-announcer]")).toContainText("Release 1.1 has started.");
  await readable(page, "a release from the past");
  await page.getByRole("button", { name: "Watch it" }).press("Enter");
  await expect(page.getByRole("button", { name: "Keep 1.1" })).toBeVisible(); // it is still waiting
  await page.getByRole("button", { name: "Go back to 1.0" }).click();
  await expect(page.getByRole("alert")).toHaveText("This is a recording, and in it 1.1 was kept. Sample mode can only show that.");
});

test("the live room is readable in every moment of a release", async ({ page }) => {
  test.setTimeout(40_000);
  await page.clock.install();
  await page.goto("/?live=1");
  await expect(page.getByText("Choose a release")).toBeVisible();
  await readable(page, "choosing");
  const start = await chooseRelease(page, "1.2");
  await holdTime(page);
  await start.click();
  const phases = ["Render is starting 1.2.", "I measure what normal looks like", "Visitors get 1.2.", "1.2 had a bad check.", "1.2 went bad.", "The helper is reading", "Visitors got 1.0 again, and it was checked."];
  for (const phase of phases) {
    await until(page, phase);
    await readable(page, phase);
  }
  await page.clock.resume();
  await page.getByRole("button", { name: "Please roll it back now" }).click();
  await expect(panel(page, "Ask about this release")).toContainText(answerTo("Please roll it back now"));
  for (const opened of await page.locator('[data-part="entry"] summary').all()) await opened.click();
  await page.getByText("Every check, with what").click();
  await readable(page, "everything open");
  await page.getByRole("button", { name: "New release" }).click();
  await readable(page, "the next one");
  expect(await primaries(page)).toBe(1);
});

test("a release can be followed without seeing the page, and the focus is never lost", async ({ page }) => {
  test.setTimeout(30_000);
  await page.goto("/?live=1&recorded=1.1");
  const heard = await listen(page);
  await page.getByRole("radio", { name: /1\.1/ }).focus();
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("radio", { name: /1\.2/ })).toBeChecked();
  await page.getByRole("button", { name: "Start release 1.2" }).press("Enter");
  await expect(page.getByText("Going on now")).toBeVisible();
  expect(await page.evaluate(() => [scrollY, document.activeElement?.tagName])).toEqual([0, "MAIN"]);
  await expect(sentence(page).getByText("Taken back, recovered")).toBeVisible(ENDED);
  for (const part of ["Release 1.2, subtitles on the book page.", "Visitors now get 1.2", "First bad check", "I sent all visitors back to 1.0", "Recovered.", "The suspect is"]) expect(await heard()).toContain(part);
  expect(await heard()).not.toContain("Under way");
});

test("the Lab says that it never touches a real system, and the release room does not", async ({ page }) => {
  await page.goto("/release"); // its address before it was the first page
  await expect(page).toHaveURL(/\/$/);
  const banner = page.getByRole("complementary", { name: "About this demo" });
  await expect(banner).toContainText("Real releases of a small demo shop");
  await openPage(page, "Scenarios");
  await expect(banner).toContainText("Nothing here touches a real system");
});
