import { inflateSync } from "node:zlib";

/**
 * Just enough of PNG and GIF to turn a row of screenshots into a small animation, so that making the README's
 * demo needs no other program. Screens have few colours and little that moves, which is what GIF is good at:
 * each picture only holds the box that changed, and what did not change inside it is left see-through.
 */

const SAME = 0xffffffff; // a pixel that did not change
const CLEAR = 255; // its place in the palette
const EXACT = 24; // the commonest colours are kept as they are, or two greys next to each other become one

/** One number per pixel, 0xRRGGBB. Reads what Chrome writes: 8 bits a channel, not interlaced. */
export function readPng(file: Buffer): { width: number; height: number; pixels: Uint32Array } {
  let [width, height, channels] = [0, 0, 0];
  const parts: Buffer[] = [];
  for (let at = 8; at < file.length; ) {
    const size = file.readUInt32BE(at);
    const type = file.toString("latin1", at + 4, at + 8);
    const body = file.subarray(at + 8, at + 8 + size);
    if (type === "IHDR") {
      [width, height, channels] = [body.readUInt32BE(0), body.readUInt32BE(4), body[9] === 6 ? 4 : 3];
      if (body[8] !== 8 || ![2, 6].includes(body[9]) || body[12] !== 0) throw new Error("This kind of PNG is not supported");
    }
    if (type === "IDAT") parts.push(body);
    at += size + 12;
  }
  const raw = inflateSync(Buffer.concat(parts));
  const row = width * channels;
  const out = new Uint8Array(row * height);
  for (let y = 0; y < height; y++) {
    const [filter, from, to] = [raw[y * (row + 1)], y * (row + 1) + 1, y * row];
    for (let i = 0; i < row; i++) {
      const left = i >= channels ? out[to + i - channels] : 0;
      const up = y > 0 ? out[to + i - row] : 0;
      let guess = 0;
      if (filter === 1) guess = left;
      else if (filter === 2) guess = up;
      else if (filter === 3) guess = (left + up) >> 1;
      else if (filter === 4) {
        const corner = i >= channels && y > 0 ? out[to + i - row - channels] : 0;
        const [a, b, c] = [Math.abs(up - corner), Math.abs(left - corner), Math.abs(left + up - 2 * corner)];
        guess = a <= b && a <= c ? left : b <= c ? up : corner;
      }
      out[to + i] = raw[from + i] + guess;
    }
  }
  const pixels = new Uint32Array(width * height);
  for (let p = 0, i = 0; p < pixels.length; p++, i += channels) pixels[p] = (out[i] << 16) | (out[i + 1] << 8) | out[i + 2];
  return { width, height, pixels };
}

const apart = (a: number, b: number) => ((a >> 16) - (b >> 16)) ** 2 + (((a >> 8) & 255) - ((b >> 8) & 255)) ** 2 + ((a & 255) - (b & 255)) ** 2;

/** Up to 255 colours: the commonest exactly, then ones that are far from those already taken, then closer ones. */
function choosePalette(counts: Map<number, number>): number[] {
  const common = [...counts].sort((a, b) => b[1] - a[1]).map(([colour]) => colour);
  const palette = common.slice(0, EXACT);
  for (const step of [32, 20, 12, 7, 4, 1])
    for (const colour of common) {
      if (palette.length === CLEAR) return palette;
      if (palette.every((p) => apart(p, colour) >= step * step)) palette.push(colour);
    }
  return palette;
}

/** GIF's compression, LZW with codes that grow from 9 to 12 bits, in blocks of at most 255 bytes. */
function compress(pixels: Uint8Array): Buffer {
  const bytes: number[] = [];
  let [bits, held, width, next] = [0, 0, 9, 258];
  const known = new Map<number, number>();
  const put = (code: number) => {
    bits |= code << held;
    held += width;
    for (; held >= 8; held -= 8, bits >>>= 8) bytes.push(bits & 255);
  };
  put(256);
  let run = pixels[0];
  for (let i = 1; i < pixels.length; i++) {
    const key = (run << 8) | pixels[i];
    const code = known.get(key);
    if (code !== undefined) {
      run = code;
      continue;
    }
    put(run);
    if (next < 4096) {
      if (next === 1 << width) width++;
      known.set(key, next++);
    } else {
      put(256);
      known.clear();
      [width, next] = [9, 258];
    }
    run = pixels[i];
  }
  put(run);
  if (next === 1 << width && width < 12) width++;
  put(257);
  if (held > 0) bytes.push(bits & 255);
  const blocks: Buffer[] = [Buffer.from([8])];
  for (let i = 0; i < bytes.length; i += 255) blocks.push(Buffer.from([Math.min(255, bytes.length - i)]), Buffer.from(bytes.slice(i, i + 255)));
  return Buffer.concat([...blocks, Buffer.from([0])]);
}

interface Change {
  x: number;
  y: number;
  width: number;
  height: number;
  pixels: Uint32Array;
  ms: number;
}

export class Gif {
  private changes: Change[] = [];
  private counts = new Map<number, number>();
  private last?: ReturnType<typeof readPng>;
  private lastFile?: Buffer;

  get seconds() {
    return this.changes.reduce((sum, c) => sum + c.ms, 0) / 1000;
  }
  get pictures() {
    return this.changes.length;
  }

  /** Show this screenshot for `ms`. When nothing changed, the one before it simply stays longer. */
  add(file: Buffer, ms: number) {
    const before = this.last;
    if (before && this.lastFile?.equals(file)) return void (this.changes[this.changes.length - 1].ms += ms);
    const now = readPng(file);
    if (before && (before.width !== now.width || before.height !== now.height)) throw new Error("Every picture must have the same size");
    let [x0, y0, x1, y1] = [now.width, now.height, -1, -1];
    for (let y = 0, p = 0; y < now.height; y++)
      for (let x = 0; x < now.width; x++, p++)
        if (!before || before.pixels[p] !== now.pixels[p]) {
          if (x < x0) x0 = x;
          if (x > x1) x1 = x;
          if (y < y0) y0 = y;
          y1 = y;
        }
    [this.last, this.lastFile] = [now, file];
    if (x1 < 0) return void (this.changes[this.changes.length - 1].ms += ms);
    const [width, height] = [x1 - x0 + 1, y1 - y0 + 1];
    const pixels = new Uint32Array(width * height);
    for (let y = 0; y < height; y++)
      for (let x = 0; x < width; x++) {
        const p = (y0 + y) * now.width + x0 + x;
        const colour = now.pixels[p];
        const same = before?.pixels[p] === colour;
        pixels[y * width + x] = same ? SAME : colour;
        if (!same) this.counts.set(colour, (this.counts.get(colour) ?? 0) + 1);
      }
    this.changes.push({ x: x0, y: y0, width, height, pixels, ms });
  }

  /** The finished file. It plays in a loop. */
  save(): Buffer {
    const { width, height } = this.last!;
    const palette = choosePalette(this.counts);
    const place = new Map<number, number>([[SAME, CLEAR]]);
    const nearest = (colour: number) => {
      let found = place.get(colour);
      if (found === undefined) {
        found = palette.reduce((best, p, i) => (apart(p, colour) < apart(palette[best], colour) ? i : best), 0);
        place.set(colour, found);
      }
      return found;
    };
    const table = Buffer.alloc(768);
    palette.forEach((colour, i) => table.writeUIntBE(colour, i * 3, 3));
    const short = (...values: number[]) => Buffer.from(Uint16Array.from(values).buffer);
    const parts: Buffer[] = [Buffer.from("GIF89a"), short(width, height), Buffer.from([0xf7, 0, 0]), table, Buffer.from([0x21, 0xff, 11]), Buffer.from("NETSCAPE2.0"), Buffer.from([3, 1, 0, 0, 0])];
    for (const c of this.changes) {
      parts.push(Buffer.from([0x21, 0xf9, 4, 0b101]), short(Math.round(c.ms / 10)), Buffer.from([CLEAR, 0]));
      parts.push(Buffer.from([0x2c]), short(c.x, c.y, c.width, c.height), Buffer.from([0]), compress(Uint8Array.from(c.pixels, nearest)));
    }
    return Buffer.concat([...parts, Buffer.from([0x3b])]);
  }
}
