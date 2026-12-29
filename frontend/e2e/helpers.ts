import { readFileSync } from "node:fs";

import { expect, type Page } from "@playwright/test";

import type { Recording } from "../src/lib/recording";

/** A recorded release, named like 1.0-1.2. The AI chose its own words, so a test looks them up here. */
export const recording = (name: string): Recording => JSON.parse(readFileSync(new URL(`../src/lib/recordings/${name}.json`, import.meta.url), "utf8"));
/** What the helper answered then. */
export const answerTo = (question: string, name = "1.0-1.2") => recording(name).answers.find(([asked]) => asked.text === question)![1].text;

/** Run a scenario from the Scenarios page and wait for its run page. Mock runs live in memory, so never reload. */
export async function runScenario(page: Page, title: string, { stay = false } = {}) {
  if (!stay) await page.goto("/lab");
  await page.getByRole("button", { name: `Run ${title}`, exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
}

/** Go to a page through the menus, without a reload. All but the release room are in the Lab. */
export async function openPage(page: Page, name: string) {
  const menu = (label: string) => page.getByRole("navigation", { name: label, exact: true });
  const inLab = name !== "Release room";
  if (inLab) await menu("Main").getByRole("link", { name: "Lab" }).click();
  await menu(inLab ? "Lab" : "Main").getByRole("link", { name }).click();
  await expect(page.getByRole("heading", { level: 1, name: new RegExp(name, "i") })).toBeVisible();
}

/** Chooses what to release in the live room, and returns the button that starts it. */
export async function chooseRelease(page: Page, version: string) {
  await openPage(page, "Release room");
  await page.getByRole("button", { name: "Try it live" }).click();
  await page.getByRole("radio", { name: new RegExp(version.replace(".", "\\.")) }).check();
  return page.getByRole("button", { name: `Start release ${version}` });
}

/** Start a release in the live room. In sample mode it is a recording that ends by itself after a few seconds. */
export async function startRelease(page: Page, version: string) {
  await (await chooseRelease(page, version)).click();
  await expect(page.getByText("Going on now")).toBeVisible();
}

/** Pairs of texts in the page content that are drawn on top of each other. */
export async function overlappingText(page: Page): Promise<string[]> {
  await page.evaluate(() => document.fonts.ready);
  return page.evaluate(() => {
    const boxes: { node: Node; line: Element | null; text: string; r: DOMRect }[] = [];
    // Text kept only for screen readers is clipped away, so it cannot cover anything.
    const clippedAway = (el: Element | null): boolean => !!el && (getComputedStyle(el).clipPath !== "none" || clippedAway(el.parentElement));
    const walker = document.createTreeWalker(document.querySelector("main")!, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode;
      const text = node.textContent!.trim();
      const parent = node.parentElement!;
      if (!text || parent.closest("title, option") || clippedAway(parent) || !parent.checkVisibility({ visibilityProperty: true })) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      const rects = parent instanceof SVGElement ? [parent.getBoundingClientRect()] : [...range.getClientRects()];
      for (const r of rects) if (r.width > 1 && r.height > 1) boxes.push({ node, line: parent.closest("svg text"), text, r });
    }
    const found: string[] = [];
    boxes.forEach((a, i) => {
      for (const b of boxes.slice(i + 1)) {
        if (a.node === b.node) continue; // two lines of one wrapped text
        if (a.line && a.line === b.line) continue; // parts of one line in a drawing, which follow each other
        const w = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left);
        const h = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
        if (w > 1 && h > 4) found.push(`"${a.text}" over "${b.text}"`); // line boxes may touch by a few pixels
      }
    });
    return found;
  });
}

/** Chart texts that stick out of their chart, so part of them is cut off. */
export async function clippedChartText(page: Page): Promise<string[]> {
  await page.evaluate(() => document.fonts.ready);
  return page.evaluate(() =>
    [...document.querySelectorAll("main svg text")].flatMap((t) => {
      const r = t.getBoundingClientRect();
      const box = t.closest("svg")!.getBoundingClientRect();
      const out = r.left < box.left - 0.5 || r.right > box.right + 0.5 || r.top < box.top - 0.5 || r.bottom > box.bottom + 0.5;
      return out ? [t.textContent!] : [];
    }),
  );
}

/** Limit labels that hide a breaching window's dot. */
export async function hiddenDots(page: Page): Promise<string[]> {
  await page.evaluate(() => document.fonts.ready);
  return page.evaluate(() =>
    [...document.querySelectorAll("main svg")].flatMap((svg) => {
      const dots = [...svg.querySelectorAll("circle")].map((c) => c.getBoundingClientRect());
      return [...svg.querySelectorAll("text")].flatMap((t) => {
        const r = t.getBoundingClientRect();
        const hit = dots.some((d) => d.left + 1 < r.right && d.right - 1 > r.left && d.top + 1 < r.bottom - 3 && d.bottom - 1 > r.top + 3);
        return hit ? [t.textContent!] : [];
      });
    }),
  );
}

/** How many pixels of something are past the right edge. The page never scrolls sideways (base.css), so they are cut off. */
export const sidewaysScroll = (page: Page) =>
  page.evaluate(() => {
    const edge = document.documentElement.clientWidth;
    /** In something that scrolls by itself, or that is only there to be read out. */
    const apart = (e: Element | null): boolean => !!e && e !== document.body && (getComputedStyle(e).overflowX !== "visible" || apart(e.parentElement));
    const out = [...document.body.querySelectorAll("*")].filter((e) => e.getBoundingClientRect().right > edge + 0.5 && !apart(e.parentElement));
    return Math.max(0, ...out.map((e) => e.getBoundingClientRect().right - edge));
  });

export interface Stop {
  tag: string;
  name: string;
  problem: string;
}

/** Everything the Tab key reaches, from the top of the page, with what is wrong with each stop. */
export async function tabStops(page: Page): Promise<Stop[]> {
  await page.evaluate(() => {
    scrollTo(0, 0);
    const start = document.createElement("span"); // tabbing starts from here, whatever had the focus before
    start.tabIndex = -1;
    document.body.prepend(start);
    start.focus();
    start.remove();
  });
  const stops: Stop[] = [];
  for (let i = 0; i < 80; i++) {
    await page.keyboard.press("Tab");
    const stop = await page.evaluate(() => {
      const e = document.activeElement as HTMLElement | null;
      if (!e || e === document.body) return null;
      const style = getComputedStyle(e);
      const r = e.getBoundingClientRect();
      const field = e as HTMLInputElement;
      const name = (e.getAttribute("aria-label") || field.labels?.[0]?.innerText || e.innerText || "").replace(/\s+/g, " ").trim();
      const problems: string[] = [];
      const width = parseFloat(style.outlineWidth);
      if (!name) problems.push("no name");
      if (style.outlineStyle === "none" || width < 2) problems.push("no focus ring");
      const reach = Math.max(0, width + parseFloat(style.outlineOffset));
      for (let box = e.parentElement; box && box !== document.body; box = box.parentElement) {
        const s = getComputedStyle(box);
        const b = box.getBoundingClientRect();
        const cutX = s.overflowX !== "visible" && (r.left - reach < b.left - 0.5 || r.right + reach > b.right + 0.5);
        const cutY = s.overflowY !== "visible" && (r.top - reach < b.top - 0.5 || r.bottom + reach > b.bottom + 0.5);
        if (cutX || cutY) problems.push("focus ring cut off");
      }
      const at = document.elementFromPoint(Math.max(1, Math.min(innerWidth - 2, r.left + Math.min(r.width / 2, 40))), Math.max(1, r.top + Math.min(r.height / 2, 20)));
      const seen = r.top >= 0 && r.top < innerHeight && !!at && (e.contains(at) || at.contains(e));
      if (!seen) problems.push("hidden behind something");
      return { tag: e.tagName.toLowerCase(), name, problem: [...new Set(problems)].join(", ") };
    });
    if (!stop) return stops;
    stops.push(stop);
  }
  throw new Error("Tab never left the page");
}

/** Buttons that share a name, and links that share one but go to different places. */
export const repeatedNames = (page: Page) =>
  page.evaluate(() => {
    const targets = new Map<string, Set<string>>();
    [...document.querySelectorAll<HTMLElement>("main a, main button")].forEach((e, i) => {
      const name = `${e.tagName} ${(e.getAttribute("aria-label") || e.innerText).trim()}`;
      targets.set(name, (targets.get(name) ?? new Set()).add(e.getAttribute("href") ?? `button ${i}`));
    });
    return [...targets].filter(([, to]) => to.size > 1).map(([name, to]) => `${name} x${to.size}`);
  });

/** Not exactly one h1, or a level that is jumped over. */
export const headingProblems = (page: Page) =>
  page.evaluate(() => {
    const levels = [...document.querySelectorAll("h1, h2, h3, h4")].filter((h) => h.checkVisibility()).map((h) => [Number(h.tagName[1]), h.textContent!] as const);
    const jumps = levels.filter(([level], i) => level > (levels[i - 1]?.[0] ?? 0) + 1).map(([level, text]) => `h${level} "${text}" jumps a level`);
    const tops = levels.filter(([level]) => level === 1).length;
    return tops === 1 ? jumps : [`${tops} h1 headings`, ...jumps];
  });

/** Text with less contrast than WCAG AA asks for (4.5, or 3 for large text), against what is really behind it. */
export const faintText = (page: Page) =>
  page.evaluate(() => {
    type Colour = [number, number, number, number];
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 1;
    const paint = canvas.getContext("2d", { willReadFrequently: true })!;
    const parse = (css: string): Colour => {
      paint.clearRect(0, 0, 1, 1);
      paint.fillStyle = css;
      paint.fillRect(0, 0, 1, 1);
      const [r, g, b, a] = paint.getImageData(0, 0, 1, 1).data;
      return [r, g, b, a / 255];
    };
    const over = (a: Colour, b: Colour) => [...[0, 1, 2].map((i) => a[i] * a[3] + b[i] * (1 - a[3])), 1] as Colour;
    const light = (c: Colour) => {
      const [r, g, b] = c.slice(0, 3).map((v) => (v / 255 <= 0.03928 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const behind = (el: Element | null): Colour => (el ? over(parse(getComputedStyle(el).backgroundColor), behind(el.parentElement)) : [0, 0, 0, 1]);
    const faint: string[] = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const el = walker.currentNode.parentElement!;
      const text = walker.currentNode.textContent!.trim();
      if (!text || !el.checkVisibility({ opacityProperty: true, visibilityProperty: true }) || el.closest(".visually-hidden, script, style, title, :disabled, [aria-disabled=true]")) continue;
      const svg = el.closest("svg");
      const box = el.closest("[data-node]")?.querySelector("rect"); // a box in a drawing is a ground too
      const ground = box ? over(parse(getComputedStyle(box).fill), behind(svg)) : behind(svg ?? el);
      const style = getComputedStyle(el);
      const [a, b] = [light(over(parse(svg ? style.fill : style.color), ground)), light(ground)].sort((x, y) => y - x);
      const ratio = (a + 0.05) / (b + 0.05);
      if (ratio < (parseFloat(style.fontSize) >= 24 ? 3 : 4.5)) faint.push(`"${text.slice(0, 40)}" ${ratio.toFixed(2)}`);
    }
    return faint;
  });
