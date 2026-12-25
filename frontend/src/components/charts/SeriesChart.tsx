import { cn } from "@/lib/cn";
import { describeSeries } from "@/lib/describe";
import { useWidth } from "@/lib/useWidth";
import { focusAlong, pointAt, type OnFocus } from "./focus";
import { HALO, ticksTo } from "./scale";

export interface Marker {
  x: number;
  label: string;
  tone: "cool" | "bad" | "ok" | "muted";
}

interface Props {
  title: string;
  /** One value per window index, or null where there is no value. */
  values: (number | null)[];
  /** Window indexes to mark as breaching. */
  breaches?: number[];
  limit?: { value: number; label: string };
  markers?: Marker[];
  format: (v: number) => string;
  /** For the readout, when it should be more exact than the axis. */
  formatExact?: (v: number) => string;
  /** Fixes the top of the axis. Otherwise it is the first round number above the data and the limit. */
  yMax?: number;
  /** Only draw windows up to and including this index (for replay). */
  upTo?: number;
  yLabel: string;
  /** The window to mark, with its value above the chart. */
  focus?: number | null;
  onFocus?: OnFocus;
  /** A word about a window for the readout, such as its verdict. */
  noteFor?: (window: number) => string;
}

const PLOT = 150; // height of the plotting area
const LANE = 15; // height of one row of marker labels
const CHAR = 6.8; // a safe width for one character of a marker label
const M = { l: 64, r: 12, b: 42 };
const STROKE = { cool: "stroke-cool", bad: "stroke-bad", ok: "stroke-ok", muted: "stroke-muted" };
const FILL = { cool: "fill-cool", bad: "fill-bad", ok: "fill-ok", muted: "fill-muted" };

/**
 * Put each marker label on its own row when the one before it would run into it. A later marker always
 * sits lower, so its line starts below the labels it would otherwise cross.
 */
function placeLabels(markers: Marker[], x: (i: number) => number, right: number) {
  const placed: { end: number; lane: number }[] = [];
  return [...markers]
    .sort((a, b) => a.x - b.x)
    .map((m) => {
      const width = m.label.length * CHAR;
      const flip = x(m.x) + 4 + width > right;
      const start = flip ? x(m.x) - 4 - width : x(m.x);
      const lane = 1 + Math.max(-1, ...placed.filter((p) => p.end > start - 4).map((p) => p.lane));
      placed.push({ end: flip ? x(m.x) : x(m.x) + 4 + width, lane });
      return { ...m, lane, flip };
    });
}

/**
 * One series per chart, one y-axis, zero baseline. The limit is a hairline with a label. Vertical
 * markers show the deploy, the fault's ground-truth start, the rollback and the recovery. The window in
 * focus gets a line, and its value stands above the chart, so nothing covers the data.
 */
export function SeriesChart({ title, values, breaches = [], limit, markers = [], format, formatExact = format, yMax, upTo, yLabel, focus = null, onFocus, noteFor }: Props) {
  const [figure, W] = useWidth<HTMLElement>(640);
  const n = values.length;
  const last = upTo === undefined ? n - 1 : Math.min(upTo, n - 1);
  const highest = Math.max(limit?.value ?? 0, ...values.filter((v): v is number => v !== null)) * 1.15 || 1;
  const yTicks = yMax === undefined ? ticksTo(highest) : [0, yMax / 2, yMax];
  const top = yTicks[yTicks.length - 1];
  const x = (i: number) => M.l + (n <= 1 ? 0 : (i / (n - 1)) * (W - M.l - M.r));
  const labels = placeLabels(markers, x, W); // from every marker, so the chart keeps its height during a replay
  const plotTop = 10 + (labels.length ? Math.max(...labels.map((m) => m.lane + 1)) * LANE : 0);
  const plotBottom = plotTop + PLOT;
  const H = plotBottom + M.b;
  const y = (v: number) => plotBottom - (Math.min(v, top) / top) * PLOT;
  const pts = values.slice(0, last + 1).flatMap((v, i) => (v === null ? [] : [{ i, v }]));
  const path = pts.map((p, k) => `${k ? "L" : "M"}${x(p.i).toFixed(1)} ${y(p.v).toFixed(1)}`).join(" ");
  // The limit label goes above its line unless the data runs through that spot. Judged on every window, so a replay never moves it.
  const limitY = limit ? y(limit.value) : 0;
  const limitLeft = W - M.r - (limit?.label.length ?? 0) * CHAR;
  const inTheWay = (from: number, to: number) => values.filter((v, i) => v !== null && x(i) > limitLeft - 8 && y(v) > limitY + from && y(v) < limitY + to).length;
  const limitBelow = inTheWay(-20, 0) > inTheWay(0, 20);
  const marked = focus !== null && focus <= last ? focus : null;
  const markedValue = marked === null ? null : values[marked];
  const xTicks = Array.from({ length: Math.floor((n - 1) / 5) + 1 }, (_, k) => k * 5);

  return (
    <figure ref={figure} className="m-0">
      <figcaption className="mb-1 flex min-h-[1lh] flex-wrap justify-between gap-x-4 text-sm text-ink-2">
        {yLabel}
        <span data-part="readout" className="text-muted">
          {marked !== null && (
            <>
              Window <span className="num font-outlier">{marked}</span>{" "}
              <span className="num font-outlier text-ink">{markedValue === null ? "no value" : formatExact(markedValue)}</span>{" "}
              <span className={breaches.includes(marked) ? "text-bad" : undefined}>{noteFor?.(marked)}</span>
            </>
          )}
        </span>
      </figcaption>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={title}
        className="h-auto w-full touch-pan-y"
        {...focusAlong((px, width) => {
          const i = pointAt((px / width) * W, { left: M.l, right: W - M.r, count: n });
          return i !== null && i <= last ? i : null;
        }, onFocus)}
      >
        <title>{title}</title>
        {yTicks.map((t) => (
          <g key={t}>
            <line x1={M.l} x2={W - M.r} y1={y(t)} y2={y(t)} className="stroke-rule" strokeWidth={1} />
            <text x={M.l - 8} y={y(t)} textAnchor="end" dominantBaseline="middle" className="num fill-muted font-outlier text-xs">{format(t)}</text>
          </g>
        ))}
        {xTicks.map((t) => (
          <text key={t} x={x(t)} y={plotBottom + 17} textAnchor="middle" className="num fill-muted font-outlier text-xs">{t}</text>
        ))}
        <text x={(M.l + W - M.r) / 2} y={H - 6} textAnchor="middle" className="fill-muted text-xs">Window</text>
        {labels.filter((m) => m.x <= last).map((m) => (
          <line key={m.label} x1={x(m.x)} x2={x(m.x)} y1={m.lane * LANE + 2} y2={plotBottom} className={STROKE[m.tone]} strokeWidth={1} />
        ))}
        {marked !== null && <line data-part="crosshair" x1={x(marked)} x2={x(marked)} y1={plotTop} y2={plotBottom} className="stroke-ink-2" strokeWidth={1} />}
        {limit && <line x1={M.l} x2={W - M.r} y1={limitY} y2={limitY} className="stroke-muted" strokeWidth={1} strokeDasharray="4 3" />}
        <path d={path} fill="none" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" className="stroke-cool" />
        {pts.filter((p) => breaches.includes(p.i)).map((p) => (
          <circle key={p.i} cx={x(p.i)} cy={y(p.v)} r={3.5} className="fill-bad" />
        ))}
        {marked !== null && markedValue !== null && <circle cx={x(marked)} cy={y(markedValue)} r={5} fill="none" strokeWidth={1.5} className="stroke-ink" />}
        {limit && <text x={W - M.r} y={limitY + (limitBelow ? 15 : -5)} textAnchor="end" className={cn("fill-muted text-xs", HALO)}>{limit.label}</text>}
        {labels.filter((m) => m.x <= last).map((m) => (
          <text key={m.label} x={x(m.x) + (m.flip ? -4 : 4)} y={m.lane * LANE + 12} textAnchor={m.flip ? "end" : "start"} className={cn("text-xs", FILL[m.tone], HALO)}>{m.label}</text>
        ))}
      </svg>
      <p className="visually-hidden">{describeSeries({ values, upTo: last, breaches, format: formatExact, limit: limit?.label })}</p>
    </figure>
  );
}
