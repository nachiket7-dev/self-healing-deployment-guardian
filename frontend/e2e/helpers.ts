import { expect, type Page } from "@playwright/test";

/** Run a scenario from the Scenarios page and wait for its run page. Mock runs live in memory, so never reload. */
export async function runScenario(page: Page, title: string) {
  await page.goto("/");
  await page.getByRole("row", { name: new RegExp(`^${title}`) }).getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
}

/** Follow a link in the top bar, without a reload. */
export async function openPage(page: Page, name: string) {
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name }).click();
  await expect(page.getByRole("heading", { level: 1, name: new RegExp(name, "i") })).toBeVisible();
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

/** How many pixels the whole page scrolls sideways. */
export const sidewaysScroll = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
