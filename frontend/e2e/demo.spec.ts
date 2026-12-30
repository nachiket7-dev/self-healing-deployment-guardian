import { writeFileSync } from "node:fs";

import { expect, test, type Locator, type Page } from "@playwright/test";

import { STEP, Video, moveTo, pass } from "./film";
import { Gif, readPng } from "./gif";
import { answerTo, recording } from "./helpers";

/**
 * `npm run demo` makes docs/demo.gif, the first page as it plays a recorded release by itself, and public/guardian.mp4,
 * the whole story with captions. Both show real recordings. Buttons are pressed with the keyboard, so that the ring
 * shows which one, and time is stepped by hand. Set DEMO_DIR to put them somewhere else.
 */
const DIR = process.env.DEMO_DIR;
const GIF = DIR ? `${DIR}/demo.gif` : "../docs/demo.gif";
const VIDEO = DIR ? `${DIR}/guardian.mp4` : "public/guardian.mp4";

test.use({ actionTimeout: 5000 });

/** The first page, at the moment when its recording begins to play. */
async function arrive(page: Page) {
  await page.clock.install({ time: new Date("2026-12-30T18:00:00") });
  await page.clock.pauseAt(new Date("2026-12-30T18:00:01"));
  await page.goto("/");
  await expect(async () => {
    await page.clock.runFor(20); // the page asks for its data in steps, and each needs time to pass
    await expect(page.getByRole("button", { name: "Pause" })).toBeVisible({ timeout: 50 });
  }).toPass({ timeout: 10_000 });
  await page.evaluate(() => document.fonts.ready);
  await page.addStyleTag({ content: 'a[href="/design"] { display: none }' }); // only developers have that page
}

/** Let the page go on until this is there. */
async function until(page: Page, target: Locator, show: () => Promise<void>, most = 200) {
  for (let i = 0; i < most; i++) {
    if (await target.isVisible()) return;
    await pass(page, STEP);
    await show();
  }
  await expect(target).toBeVisible({ timeout: 1 });
}

test.describe("the GIF", () => {
  test.use({ viewport: { width: 1280, height: 830 }, deviceScaleFactor: 1.5 });

  test("record the GIF @demo", async ({ page }) => {
    test.setTimeout(120_000);
    const gif = new Gif();
    let shot: Buffer = Buffer.alloc(0);
    const show = async (ms = STEP) => gif.add((shot = await page.screenshot()), ms);

    await arrive(page);
    await show(1200);
    await until(page, page.getByText("What was really wrong"), show, 300);
    await until(page, page.getByRole("button", { name: "Replay" }), show); // somebody said yes to what was suggested
    await show(4000);
    await moveTo(page, page.getByText("What was really wrong"), show);
    await show(4500);

    const file = gif.save();
    writeFileSync(GIF, file);
    console.log(`${GIF}: ${(file.length / 1e6).toFixed(2)} MB, ${gif.seconds.toFixed(1)} s, ${gif.pictures} pictures`);
    expect(file.length).toBeLessThan(3_000_000);

    // Let the browser read the file back: it must be whole, and end on the picture that was on the screen.
    const read = await page.evaluate(async (base64) => {
      const data = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
      const decoder = new ImageDecoder({ data, type: "image/gif" });
      await decoder.tracks.ready;
      await decoder.completed;
      const count = decoder.tracks.selectedTrack!.frameCount;
      const { image } = await decoder.decode({ frameIndex: count - 1 });
      const canvas = new OffscreenCanvas(image.displayWidth, image.displayHeight);
      const paint = canvas.getContext("2d")!;
      paint.drawImage(image, 0, 0);
      const { data: rgba } = paint.getImageData(0, 0, canvas.width, canvas.height);
      const pixels: number[] = [];
      for (let i = 0; i < rgba.length; i += 4 * 97) pixels.push((rgba[i] << 16) | (rgba[i + 1] << 8) | rgba[i + 2]);
      return { count, pixels };
    }, file.toString("base64"));
    expect(read.count).toBe(gif.pictures);
    const wanted = readPng(shot).pixels;
    const off = read.pixels.map((p, i) => Math.max(...[16, 8, 0].map((s) => Math.abs(((p >> s) & 255) - ((wanted[i * 97] >> s) & 255)))));
    expect(Math.max(...off)).toBeLessThan(40);
    expect(off.reduce((a, b) => a + b, 0) / off.length).toBeLessThan(1);
  });
});

const recordedOn = (name: string) => new Date(recording(name).release.started_at).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const DAY = [...new Set([recordedOn("1.0-1.2"), recordedOn("1.0-1.2a")])].join(" and ");
const SOURCE = `Real releases of a demo shop on Render, recorded on ${DAY}. The requests are test requests, and the waiting is cut short.`;
const READING = recording("1.0-1.2").frames.at(-1)!.thread.find((e) => e.basis === "reading")!.text;
const QUESTION = "What should I change in the code?";
const BAND = 135; // for the captions, under the page
const STYLE = `
  #caption, #about { position: fixed; z-index: 99; box-sizing: border-box }
  #caption { inset: auto 0 0; height: ${BAND}px; display: grid; align-content: center; gap: 7px; padding: 0 64px; background: var(--color-paper-3); border-top: 1px solid var(--color-rule-2) }
  #caption p { margin: 0; max-width: none; font-size: 34px; line-height: 1.2; font-weight: 500; letter-spacing: -0.015em; color: var(--color-ink) }
  #caption p + p { font-size: 17px; font-weight: 400; letter-spacing: 0; color: var(--color-muted) }
  #about { border: 2px solid var(--color-ink-2); border-radius: 8px }
  body { padding-bottom: ${BAND}px }`;

test.describe("the video", () => {
  test.use({ viewport: { width: 1440, height: 810 }, deviceScaleFactor: 4 / 3 });

  test("record the video @demo", async ({ page, browser, baseURL }) => {
    test.setTimeout(300_000);
    const video = await Video.open(browser, baseURL!, 1920, 1080);
    let shot: Buffer = Buffer.alloc(0);
    const show = async () => video.add((shot = await page.screenshot()), STEP);

    /**
     * Words, with time to read them, and a thin line round what they are about. Meanwhile the page waits, and only its
     * dots move, unless it `goes` on.
     */
    const say = async (text: string, ms: number, about?: Locator, goes = false) => {
      const box = await about?.evaluate((e) => {
        const { x, y, width, height } = e.getBoundingClientRect();
        return { x, y, width, height: height - (e.matches('[data-part="entry"]') ? parseFloat(getComputedStyle(e).paddingBottom) : 0) }; // without the gap to the next entry
      });
      await page.evaluate(({ text, box }) => {
        document.querySelector("#caption p")!.textContent = text;
        const line = document.querySelector<HTMLElement>("#about")!;
        line.hidden = !box;
        if (box) Object.assign(line.style, { left: `${box.x - 6}px`, top: `${box.y - 6}px`, width: `${box.width + 12}px`, height: `${box.height + 12}px` });
      }, { text, box });
      for (let t = 0; t < ms; t += STEP) {
        await pass(page, goes ? STEP : 0, STEP);
        await show();
      }
      await page.evaluate(() => (document.querySelector<HTMLElement>("#about")!.hidden = true));
    };
    const press = async (name: string) => {
      const button = page.getByRole("button", { name, exact: true });
      await button.focus();
      await say(await page.locator("#caption p").first().innerText(), 900); // long enough to see the ring
      await button.press("Enter");
    };
    const goOn = (target: Locator) => until(page, target, show);
    const stands = page.getByRole("group", { name: "How it stands" });
    const place = (version: "v1" | "v2") => page.locator(`[data-node="${version}"]`);
    const entry = (text: string) => page.locator('[data-part="entry"]').filter({ hasText: text }).first();
    const panel = (name: string) => page.locator("section").filter({ has: page.getByRole("heading", { level: 2, name }) }).last();

    await arrive(page);
    await page.addStyleTag({ content: STYLE });
    await page.evaluate((source) => {
      const add = (parent: Element, tag: string, more: object) => parent.appendChild(Object.assign(document.createElement(tag), more));
      const band = add(document.body, "div", { id: "caption" });
      add(band, "p", {});
      add(band, "p", { textContent: source });
      add(document.body, "div", { id: "about", hidden: true });
    }, SOURCE);
    await page.keyboard.press("Tab"); // the ring only shows for somebody who uses the keyboard
    await page.evaluate(() => (document.activeElement as HTMLElement).blur());

    await say("This guardian puts new versions of an app online, and takes bad ones back.", 4500, undefined, true);
    await press("Try it live");
    await goOn(page.getByText("Choose a release"));
    await page.getByRole("radio", { name: /^1\.2,/ }).check();
    await moveTo(page, panel("Bookshop, visitors get 1.0"), show);
    await say("A small shop gets a new version. Is it a good one? Nobody told the guardian.", 5000, page.locator("label").filter({ hasText: "1.2, subtitles" }));
    await press("Start release 1.2");
    await goOn(stands.getByText(/Render is starting/));
    await moveTo(page, stands, show);
    await say("It goes online for real, beside the old version. Visitors notice nothing yet.", 5000, place("v2"));
    await goOn(entry("First bad check"));
    await say("Then visitors get the new one, and some pages break. That could be chance.", 5000, place("v2"));
    await goOn(entry("3 bad checks in a row"));
    await say("Three bad checks in a row are not chance. Everybody is back on the old version.", 5500, stands.getByText(/1\.2 went bad/));
    await goOn(entry("Recovered."));
    await say("Only after three good checks does it say that the shop has recovered.", 4500, place("v1"));
    await goOn(entry(READING));
    await moveTo(page, panel("What was really wrong"), show);
    await say("Fixed rules look for the change that did it, in the errors and in the code.", 5000, entry("The suspect is"));
    await say("Then an AI explains what the new code gets wrong. It can only talk, never act.", 6000, entry(READING));
    await say("At the end you see the answer. Neither the guardian nor the AI was told.", 5000, panel("What was really wrong"));

    const ask = panel("Ask about this release");
    await moveTo(page, ask, show);
    await say("Ask it what to change, and it writes the new line.", 1000);
    await press(QUESTION);
    await goOn(ask.getByText(answerTo(QUESTION)));
    await say("Ask it what to change, and it writes the new line. Only you can use it.", 5000, ask.locator('[data-who="helper"]'));

    await moveTo(page, stands, show);
    await say("It also suggests what to do next. A person says yes or no.", 5000, page.getByRole("group", { name: "What to do next" }));
    await press("Release 1.2a");
    const quietly = async () => {};
    await until(page, stands.getByText(/Render is starting 1\.2a/), quietly);
    await moveTo(page, stands, quietly, 1);
    await say("So the same release goes online again, without the change that broke it.", 4500, place("v2"));

    // The rest of the second release looks like the first one, so only its end is shown.
    await until(page, page.getByRole("button", { name: "Keep 1.2a" }), quietly, 400);
    await moveTo(page, stands, quietly, 1);
    await say("Now it stays good. Whether to keep it is up to a person again.", 4500, page.getByRole("group", { name: "Keep 1.2a, or not?" }));
    await press("Keep 1.2a");
    await goOn(stands.getByText("Kept", { exact: true }));
    await moveTo(page, panel("Who decided what"), show);
    await say("Everything that was decided is written down, with who decided it.", 4500, panel("Who decided what"));
    await say("Try it: nachiket7-dev.github.io/self-healing-deployment-guardian", 4000);

    const file = await video.save();
    writeFileSync(VIDEO, file);
    console.log(`${VIDEO}: ${(file.length / 1e6).toFixed(2)} MB, ${video.seconds.toFixed(1)} s`);
    expect(file.length).toBeLessThan(6_000_000);
    expect(video.seconds).toBeLessThan(90);
    const { off, ...size } = await video.play(file, shot);
    expect(size).toEqual({ width: 1920, height: 1080, seconds: video.seconds });
    expect(off).toBeLessThan(2); // of 255
  });
});
