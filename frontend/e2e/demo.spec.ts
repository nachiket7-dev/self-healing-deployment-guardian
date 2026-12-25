import { writeFileSync } from "node:fs";

import { expect, test, type Page } from "@playwright/test";

import { Gif, readPng } from "./gif";

/**
 * `npm run demo` records docs/demo.gif: run Hard fault, press Replay, and watch the rollback. It uses the keyboard,
 * so the ring shows what is pressed. Time is stepped by hand, so a slow computer records the same demo as a fast one.
 */
const FILE = process.env.DEMO_FILE ?? "../docs/demo.gif";
const STEP = 80; // ms between two pictures
const LAST_WINDOW = 17; // recovery is verified in window 13, and the rest of the run looks the same
const MAX_BYTES = 3_000_000;

test.use({ viewport: { width: 1280, height: 830 }, deviceScaleFactor: 1.5 });

/** Move the page's timers and animations on by `ms`. */
async function pass(page: Page, ms: number) {
  await page.clock.runFor(ms);
  await page.evaluate((ms) => {
    const w = window as unknown as { played?: WeakMap<Animation, number> };
    const played = (w.played ??= new WeakMap());
    for (const a of document.getAnimations()) {
      if (!played.has(a)) a.pause();
      const target = (a.effect as KeyframeEffect).target!;
      const still = a instanceof CSSAnimation && getComputedStyle(target).animationPlayState === "paused";
      const at = (played.get(a) ?? 0) + (still ? 0 : ms);
      played.set(a, at);
      if (at >= Number(a.effect!.getComputedTiming().endTime)) a.finish();
      else a.currentTime = at;
    }
  }, ms);
}

test("record the demo @demo", async ({ page }) => {
  test.setTimeout(120_000);
  const gif = new Gif();
  let shot: Buffer = Buffer.alloc(0);
  const show = async (ms: number) => {
    shot = await page.screenshot();
    gif.add(shot, ms);
  };

  await page.clock.install({ time: new Date("2026-12-25T12:00:00") });
  await page.goto("/");
  const run = page.getByRole("button", { name: "Run Hard fault", exact: true });
  await expect(run).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await page.clock.pauseAt(new Date("2026-12-25T12:01:00"));
  await page.keyboard.press("Tab"); // the ring only shows for someone who uses the keyboard
  await run.focus();
  await pass(page, 500);
  await show(1800);

  await page.keyboard.press("Enter");
  const replay = page.getByRole("button", { name: "Replay" });
  await expect(async () => {
    await pass(page, 100); // the page asks for its data in steps, and each needs time to pass
    await expect(replay).toBeVisible({ timeout: 50 });
  }).toPass({ timeout: 10_000 });
  await page.evaluate(() => document.fonts.ready);
  await replay.focus();
  await pass(page, 500);
  await show(1800);

  await page.keyboard.press("Space");
  const timeline = page.locator("section").filter({ has: page.getByRole("heading", { name: "Timeline" }) });
  await timeline.evaluate((e) => scrollBy(0, e.getBoundingClientRect().top - 56 - 16)); // under the top bar
  const slider = page.getByRole("slider");
  while (Number(await slider.inputValue()) < LAST_WINDOW) {
    await pass(page, STEP);
    await show(STEP);
  }
  await page.keyboard.press("Space"); // pause
  await pass(page, 500);
  await show(3000);

  const file = gif.save();
  writeFileSync(FILE, file);
  console.log(`${FILE}: ${(file.length / 1e6).toFixed(2)} MB, ${gif.seconds.toFixed(1)} s, ${gif.pictures} pictures`);
  expect(file.length).toBeLessThan(MAX_BYTES);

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
