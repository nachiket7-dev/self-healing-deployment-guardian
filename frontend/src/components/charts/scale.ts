/** Round axis values from zero to just above `max`: steps of 1, 2 or 5 times a power of ten. */
export function ticksTo(max: number): number[] {
  const rough = max / 3;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].find((s) => s * power >= rough)! * power;
  return Array.from({ length: Math.ceil(max / step) + 1 }, (_, i) => i * step);
}

/** Keeps a chart label readable where a line passes behind it. */
export const HALO = "stroke-paper-2 stroke-4 [paint-order:stroke]";
