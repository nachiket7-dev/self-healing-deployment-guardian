/**
 * Just enough of MP4 to hold what Chrome's own H.264 encoder writes, so that making the video needs no other program.
 * One track of pictures, no sound. Each picture has its own length, because on most of them nothing changes.
 */
export interface Picture {
  data: Buffer;
  ms: number;
  /** Can be shown without the ones before it, so a player can jump here. */
  key: boolean;
}

const join = (parts: (Buffer | string)[]) => Buffer.concat(parts.map((p) => (typeof p === "string" ? Buffer.from(p, "latin1") : p)));
const u32 = (...numbers: number[]) => join(numbers.map((n) => Buffer.from([n >>> 24, n >>> 16, n >>> 8, n])));
const u16 = (...numbers: number[]) => join(numbers.map((n) => Buffer.from([n >>> 8, n])));
const box = (type: string, ...parts: (Buffer | string)[]) => {
  const body = join(parts);
  return join([u32(body.length + 8), type, body]);
};

const PER_SECOND = 1000; // times are in milliseconds
const UPRIGHT = u32(0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000); // not turned, not scaled
const BT709 = join(["nclx", u16(1, 1, 1), "\0"]); // which RGB the encoder's colours stand for

/** `setup` is what the encoder calls the description: a player must read it before the first picture. */
export function mp4(width: number, height: number, setup: Buffer, pictures: Picture[]): Buffer {
  const length = pictures.reduce((sum, p) => sum + p.ms, 0);
  const keys = pictures.flatMap((p, i) => (p.key ? [i + 1] : []));
  const movie = (start: number) =>
    box("moov",
      box("mvhd", u32(0, 0, 0, PER_SECOND, length, 0x10000), u16(0x100, 0), u32(0, 0), UPRIGHT, u32(0, 0, 0, 0, 0, 0, 2)),
      box("trak",
        box("tkhd", u32(3, 0, 0, 1, 0, length, 0, 0), u16(0, 0, 0, 0), UPRIGHT, u32(width << 16, height << 16)),
        box("mdia",
          box("mdhd", u32(0, 0, 0, PER_SECOND, length), u16(0x55c4, 0)),
          box("hdlr", u32(0, 0), "vide", u32(0, 0, 0), "Pictures\0"),
          box("minf",
            box("vmhd", u32(1, 0, 0)),
            box("dinf", box("dref", u32(0, 1), box("url ", u32(1)))),
            box("stbl",
              box("stsd", u32(0, 1),
                box("avc1", u16(0, 0, 0, 1, 0, 0), u32(0, 0, 0), u16(width, height), u32(72 << 16, 72 << 16, 0), u16(1), "\0".repeat(32), u16(24, 0xffff), box("avcC", setup), box("colr", BT709))),
              box("stts", u32(0, pictures.length, ...pictures.flatMap((p) => [1, p.ms]))),
              box("stss", u32(0, keys.length, ...keys)),
              box("stsc", u32(0, 1, 1, pictures.length, 1)),
              box("stsz", u32(0, 0, pictures.length, ...pictures.map((p) => p.data.length))),
              box("stco", u32(0, 1, start)))))));
  const type = box("ftyp", "isom", u32(0x200), "isomiso2avc1mp41");
  const start = type.length + movie(0).length + 8;
  return join([type, movie(start), box("mdat", ...pictures.map((p) => p.data))]);
}
