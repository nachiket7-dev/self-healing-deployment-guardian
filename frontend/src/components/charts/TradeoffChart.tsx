import { cn } from "@/lib/cn";
import { formatPercent } from "@/lib/format";
import type { TradeoffPoint } from "@/lib/tuning";
import { useWidth } from "@/lib/useWidth";
import { HALO, ticksTo } from "./scale";

const PLOT = 200; // height of the plotting area
const M = { l: 56, r: 28, t: 56, b: 42 }; // the top leaves room for three rows of labels over a point
const ROW = 15; // height of one row of labels
const NEAR = 16; // points closer than this share one label

type Placed = TradeoffPoint & { delay: number };

/**
 * How long a fault takes to confirm against how often a good release is rolled back. Each dot is one count
 * of bad windows in a row, joined in order. Down and to the left is better.
 */
export function TradeoffChart({ title, points }: { title: string; points: TradeoffPoint[] }) {
  const [figure, W] = useWidth<HTMLElement>(640);
  const drawn = points.filter((p): p is Placed => p.delay !== null);
  const xTicks = ticksTo(Math.max(5, ...drawn.map((p) => p.delay)));
  const yTicks = ticksTo(Math.max(0.1, ...drawn.map((p) => p.falseRate)));
  const bottom = M.t + PLOT;
  const x = (s: number) => M.l + (s / xTicks[xTicks.length - 1]) * (W - M.l - M.r);
  const y = (rate: number) => bottom - (rate / yTicks[yTicks.length - 1]) * PLOT;
  // The default sits off the line when your other settings differ from it.
  const line = drawn.filter((p) => !p.base || p.yours || drawn.filter((q) => q.count === p.count).length === 1).sort((a, b) => a.count - b.count);

  const groups: Placed[][] = [];
  for (const p of [...drawn].sort((a, b) => a.count - b.count)) {
    const near = groups.find(([q]) => Math.abs(x(q.delay) - x(p.delay)) < NEAR && Math.abs(y(q.falseRate) - y(p.falseRate)) < NEAR);
    if (near) near.push(p);
    else groups.push([p]);
  }

  return (
    <figure ref={figure} className="m-0">
      <figcaption className="mb-1 text-sm text-ink-2">Good releases rolled back by mistake</figcaption>
      <svg viewBox={`0 0 ${W} ${bottom + M.b}`} role="img" aria-label={title} className="h-auto w-full">
        <title>{title}</title>
        {yTicks.map((t) => (
          <g key={t}>
            <line x1={M.l} x2={W - M.r} y1={y(t)} y2={y(t)} className="stroke-rule" strokeWidth={1} />
            <text x={M.l - 8} y={y(t)} textAnchor="end" dominantBaseline="middle" className="num fill-muted font-outlier text-xs">{formatPercent(t)}</text>
          </g>
        ))}
        {xTicks.map((t) => (
          <text key={t} x={x(t)} y={bottom + 17} textAnchor="middle" className="num fill-muted font-outlier text-xs">{`${t} s`}</text>
        ))}
        <text x={(M.l + W - M.r) / 2} y={bottom + M.b - 6} textAnchor="middle" className="fill-muted text-xs">Time to confirm the fault</text>
        <path d={line.map((p, k) => `${k ? "L" : "M"}${x(p.delay).toFixed(1)} ${y(p.falseRate).toFixed(1)}`).join(" ")} fill="none" strokeWidth={2} strokeLinejoin="round" className="stroke-cool" />
        {groups.map((group) => {
          const [{ delay, falseRate }] = group;
          const yours = group.some((p) => p.yours);
          const base = group.some((p) => p.base);
          const names = [...(base ? ["default"] : []), ...(yours ? ["yours"] : [])];
          return (
            <g key={group.map((p) => `${p.count}${p.base}`).join()}>
              <circle cx={x(delay)} cy={y(falseRate)} r={yours ? 6 : 4} className={yours ? "fill-accent" : "fill-cool"} />
              {base && <circle cx={x(delay)} cy={y(falseRate)} r={9} fill="none" strokeWidth={1.5} className="stroke-ink-2" />}
              <text x={x(delay)} y={y(falseRate) - 14} textAnchor="middle" className={cn("num fill-ink font-outlier text-xs", HALO)}>{[...new Set(group.map((p) => p.count))].join(", ")}</text>
              {names.map((name, i) => (
                <text key={name} x={x(delay)} y={y(falseRate) - 14 - ROW * (i + 1)} textAnchor="middle" className={cn("text-xs", name === "yours" ? "fill-accent" : "fill-ink-2", HALO)}>{name}</text>
              ))}
            </g>
          );
        })}
      </svg>
      <ul className="visually-hidden">
        {points.map((p) => (
          <li key={`${p.count}${p.base}`}>
            {p.count} bad windows in a row{p.base && ", the default"}{p.yours && ", your settings"}: {p.delay === null ? "never confirmed" : `confirmed after ${p.delay.toFixed(1)} s`}, {formatPercent(p.falseRate)} of good releases rolled back
          </li>
        ))}
      </ul>
    </figure>
  );
}
