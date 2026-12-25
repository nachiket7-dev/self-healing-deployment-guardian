import { cn } from "@/lib/cn";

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
  yMax?: number;
  /** Only draw windows up to and including this index (for replay). */
  upTo?: number;
  yLabel: string;
}

const W = 640;
const H = 220;
const M = { l: 56, r: 12, t: 22, b: 30 };
const STROKE = { cool: "stroke-cool", bad: "stroke-bad", ok: "stroke-ok", muted: "stroke-muted" };
const FILL = { cool: "fill-cool", bad: "fill-bad", ok: "fill-ok", muted: "fill-muted" };

/**
 * One series per chart, one y-axis, zero baseline. The limit is a hairline with a label. Vertical
 * markers show the deploy, the fault's ground-truth start, the rollback and the recovery.
 */
export function SeriesChart({ title, values, breaches = [], limit, markers = [], format, yMax, upTo, yLabel }: Props) {
  const n = values.length;
  const last = upTo === undefined ? n - 1 : Math.min(upTo, n - 1);
  const top = yMax ?? (Math.max(limit?.value ?? 0, ...values.filter((v): v is number => v !== null)) * 1.15 || 1);
  const x = (i: number) => M.l + (n <= 1 ? 0 : (i / (n - 1)) * (W - M.l - M.r));
  const y = (v: number) => H - M.b - (Math.min(v, top) / top) * (H - M.t - M.b);
  const pts = values.slice(0, last + 1).flatMap((v, i) => (v === null ? [] : [{ i, v }]));
  const path = pts.map((p, k) => `${k ? "L" : "M"}${x(p.i).toFixed(1)} ${y(p.v).toFixed(1)}`).join(" ");
  const yTicks = [0, 0.5, 1].map((f) => f * top);
  const xTicks = Array.from({ length: Math.floor((n - 1) / 5) + 1 }, (_, k) => k * 5);

  return (
    <figure className="m-0">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title} className="h-auto w-full">
        <title>{title}</title>
        {yTicks.map((t) => (
          <g key={t}>
            <line x1={M.l} x2={W - M.r} y1={y(t)} y2={y(t)} className="stroke-rule" strokeWidth={1} />
            <text x={M.l - 8} y={y(t)} textAnchor="end" dominantBaseline="middle" className="num fill-muted font-outlier text-xs">{format(t)}</text>
          </g>
        ))}
        {xTicks.map((t) => (
          <text key={t} x={x(t)} y={H - 10} textAnchor="middle" className="num fill-muted font-outlier text-xs">{t}</text>
        ))}
        <text x={(M.l + W - M.r) / 2} y={H - 0} textAnchor="middle" className="fill-muted text-xs">Window</text>
        {limit && (
          <g>
            <line x1={M.l} x2={W - M.r} y1={y(limit.value)} y2={y(limit.value)} className="stroke-muted" strokeWidth={1} strokeDasharray="4 3" />
            <text x={W - M.r} y={y(limit.value) - 5} textAnchor="end" className="fill-muted text-xs">{limit.label}</text>
          </g>
        )}
        {markers.filter((m) => m.x <= last).map((m, k) => (
          <g key={m.label}>
            <line x1={x(m.x)} x2={x(m.x)} y1={M.t - 4} y2={H - M.b} className={STROKE[m.tone]} strokeWidth={1} />
            <text x={x(m.x) + 4} y={M.t + 4 + (k % 2) * 11} className={cn("text-xs", FILL[m.tone])}>{m.label}</text>
          </g>
        ))}
        <path d={path} fill="none" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" className="stroke-cool" />
        {pts.filter((p) => breaches.includes(p.i)).map((p) => (
          <circle key={p.i} cx={x(p.i)} cy={y(p.v)} r={3.5} className="fill-bad" />
        ))}
        <text transform={`translate(12 ${(H - M.b + M.t) / 2}) rotate(-90)`} textAnchor="middle" className="fill-muted text-xs">{yLabel}</text>
      </svg>
    </figure>
  );
}
