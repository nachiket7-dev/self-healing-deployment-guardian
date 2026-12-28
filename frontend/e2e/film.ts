import type { Browser, Locator, Page } from "@playwright/test";

import { mp4, type Picture } from "./mp4";

export const STEP = 80; // ms between two pictures

/**
 * Move the page on by hand, so that a slow computer records the same as a fast one: its timers by `ms`, and what is
 * animated by `moves`. With timers that stand still, a release waits for the reader while its dots go on.
 */
export async function pass(page: Page, ms: number, moves = ms) {
  if (ms > 0) await page.clock.runFor(ms);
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
  }, moves);
}

/** Pictures go in one by one, and a video comes out. Chrome does the encoding, in a page of its own. */
export class Video {
  private last: Buffer = Buffer.alloc(0);
  private at = 0;
  private times: number[] = [];

  private constructor(private studio: Page, readonly width: number, readonly height: number) {}

  static async open(browser: Browser, url: string, width: number, height: number) {
    const studio = await (await browser.newContext()).newPage();
    await studio.route("**/studio", (route) => route.fulfill({ contentType: "text/html", body: "<!doctype html>" }));
    await studio.goto(new URL("/studio", url).href); // a page of this server, because only a safe one may encode
    await studio.evaluate(([width, height]) => {
      const out = { chunks: [] as { data: Uint8Array; key: boolean }[], setup: new Uint8Array(), error: "" };
      const encoder = new VideoEncoder({
        output: (chunk, about) => {
          const data = new Uint8Array(chunk.byteLength);
          chunk.copyTo(data);
          out.chunks.push({ data, key: chunk.type === "key" });
          if (about?.decoderConfig?.description) out.setup = new Uint8Array(about.decoderConfig.description as ArrayBuffer);
        },
        error: (e) => (out.error = String(e)),
      });
      encoder.configure({ codec: "avc1.640028", width, height, framerate: 12.5, bitrateMode: "quantizer", latencyMode: "quality", avc: { format: "avc" } });
      Object.assign(window, { out, encoder });
    }, [width, height]);
    return new Video(studio, width, height);
  }

  async add(png: Buffer, ms: number) {
    if (!png.equals(this.last)) {
      const key = this.times.length === 0 || this.at - this.times.at(-1)! > 5000 || this.times.length % 60 === 0;
      await this.studio.evaluate(async ({ png, at, key }) => {
        const { encoder, out } = window as unknown as { encoder: VideoEncoder; out: { error: string } };
        const picture = await createImageBitmap(await (await fetch(`data:image/png;base64,${png}`)).blob());
        const frame = new VideoFrame(picture, { timestamp: at * 1000 });
        encoder.encode(frame, { keyFrame: key, avc: { quantizer: 22 } } as VideoEncoderEncodeOptions);
        frame.close();
        picture.close();
        while (encoder.encodeQueueSize > 4) await new Promise((done) => encoder.addEventListener("dequeue", done, { once: true }));
        if (out.error) throw new Error(out.error);
      }, { png: png.toString("base64"), at: this.at, key });
      this.last = png;
      this.times.push(this.at);
    }
    this.at += ms;
  }

  get seconds() {
    return this.at / 1000;
  }

  async save(): Promise<Buffer> {
    const { setup, chunks } = await this.studio.evaluate(async () => {
      const { encoder, out } = window as unknown as { encoder: VideoEncoder; out: { chunks: { data: Uint8Array; key: boolean }[]; setup: Uint8Array } };
      await encoder.flush();
      const text = (bytes: Uint8Array) => btoa(Array.from(bytes, (b) => String.fromCharCode(b)).join(""));
      return { setup: text(out.setup), chunks: out.chunks.map((c) => ({ data: text(c.data), key: c.key })) };
    });
    const ends = [...this.times.slice(1), this.at];
    const pictures = chunks.map(({ data, key }, i): Picture => ({ data: Buffer.from(data, "base64"), key, ms: ends[i] - this.times[i] }));
    if (pictures.length !== this.times.length) throw new Error(`${this.times.length} pictures went in, and ${pictures.length} came out.`);
    return mp4(this.width, this.height, Buffer.from(setup, "base64"), pictures);
  }

  /** Let the browser play the file: how big and how long it is, and how far its last picture is from this one, of 255. */
  async play(file: Buffer, last: Buffer) {
    await this.studio.route("**/film.mp4", (route) => route.fulfill({ contentType: "video/mp4", body: file }));
    return this.studio.evaluate(async (last) => {
      const film = document.createElement("video");
      film.muted = true;
      film.src = URL.createObjectURL(await (await fetch("/film.mp4")).blob());
      await new Promise((done, failed) => {
        film.onloadeddata = done;
        film.onerror = () => failed(new Error(film.error?.message));
      });
      film.currentTime = film.duration - 0.01;
      await new Promise((done) => (film.onseeked = done));
      const pixels = (source: CanvasImageSource) => {
        const paint = new OffscreenCanvas(film.videoWidth, film.videoHeight).getContext("2d")!;
        paint.drawImage(source, 0, 0);
        return paint.getImageData(0, 0, film.videoWidth, film.videoHeight).data;
      };
      const seen = pixels(film);
      const wanted = pixels(await createImageBitmap(await (await fetch(`data:image/png;base64,${last}`)).blob()));
      const off = seen.reduce((sum, value, i) => sum + Math.abs(value - wanted[i]), 0) / (seen.length * 0.75); // a quarter of it is opacity
      return { width: film.videoWidth, height: film.videoHeight, seconds: film.duration, off };
    }, last.toString("base64"));
  }
}

/** Scroll so that this stands right under the top bar, over a few pictures. */
export async function moveTo(page: Page, target: Locator, show: () => Promise<void>, steps = 6) {
  const far = await target.evaluate((e) => {
    const most = document.documentElement.scrollHeight - innerHeight - scrollY;
    return Math.min(e.getBoundingClientRect().top - document.querySelector("header")!.getBoundingClientRect().height - 16, most);
  });
  const from = await page.evaluate(() => scrollY);
  for (let i = 1; i <= steps; i++) {
    const part = 1 - (1 - i / steps) ** 3;
    await page.evaluate((y) => scrollTo(0, y), Math.round(from + far * part));
    await show();
  }
}
