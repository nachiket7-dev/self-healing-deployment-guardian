import type { ReactNode } from "react";

import { cn } from "@/lib/cn";
import { describeWindow } from "@/lib/describe";
import { formatMs, formatPercent } from "@/lib/format";
import type { WindowRow } from "@/lib/types";
import { useWidth } from "@/lib/useWidth";

export type Tone = "cool" | "bad" | "ok" | "muted";
type Version = WindowRow["version"];

const VERSIONS: Version[] = ["v1", "v2"];
const BOX = 84; // height of a version
const SPACE = 14; // between the two versions
const SMALL = 68; // height of the traffic and router boxes
const LINE = 17; // one line of text in a box
const EDGE = 1.5; // room for an outline at the border of the drawing
const SPEED = 70; // pixels a dot travels in a second
const USUAL_GAP = 16; // pixels between dots in an ordinary window

const STROKE: Record<Tone, string> = { cool: "stroke-cool", bad: "stroke-bad", ok: "stroke-ok", muted: "stroke-rule-2" };
const BOX_FILL: Record<Tone, string> = { cool: "fill-cool-soft", bad: "fill-bad-soft", ok: "fill-ok-soft", muted: "fill-paper-2" };
const TEXT: Record<Tone, string> = { cool: "fill-cool", bad: "fill-bad", ok: "fill-ok", muted: "fill-muted" };

/** How the version serving this window is doing. An unresolved incident stays red, however good a single window looks. */
function health(w: WindowRow): { tone: Tone; word: string } {
  if (w.state_after === "unresolved") return { tone: "bad", word: "Needs a person" };
  if (w.verdict === "breach") return { tone: "bad", word: "Breaching" };
  if (w.verdict === "no_data") return { tone: "muted", word: "Too few requests" };
  if (w.state_after === "resolved") return { tone: "ok", word: "Recovery verified" };
  return { tone: "cool", word: "Healthy" };
}

/**
 * Pixels between two dots. Half the requests means twice the gap. It moves in steps of two, so the ordinary
 * difference between two windows does not make the dots jump.
 */
export function dotGap(requests: number, usual: number): number | null {
  if (requests <= 0) return null;
  const steps = Math.round(Math.log2(usual / requests));
  return USUAL_GAP * 2 ** Math.max(-1, Math.min(3, steps));
}

function median(values: number[]): number {
  const sorted = values.filter((v) => v > 0).sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)] ?? 1;
}

/** Everything on one row, with the versions one above the other at the end of it. */
function roomy(W: number) {
  const [small, wide] = [104, 200];
  const H = 2 * BOX + SPACE + 2 * EDGE;
  const middle = H / 2;
  const x = W - EDGE - wide;
  const router = (EDGE + small + x) / 2 - small / 2;
  const at = { v1: { x, y: EDGE }, v2: { x, y: EDGE + BOX + SPACE } };
  const toVersion = (v: Version) => {
    const [from, y] = [router + small, at[v].y + BOX / 2];
    const bend = (from + x) / 2;
    return `M${from} ${middle}C${bend} ${middle} ${bend} ${y} ${x} ${y}`;
  };
  return { H, small, wide, middle, router, at, toVersion };
}

/** For a phone: the versions side by side under the router, so the lines to them stay long enough to see the switch. */
function narrow(W: number) {
  const [small, drop] = [76, 44];
  const wide = (W - 2 * EDGE - SPACE) / 2;
  const router = (W - small) / 2;
  const [bottom, y] = [EDGE + SMALL, EDGE + SMALL + drop];
  const at = { v1: { x: EDGE, y }, v2: { x: EDGE + wide + SPACE, y } };
  const toVersion = (v: Version) => {
    const [from, to, bend] = [W / 2, at[v].x + wide / 2, bottom + drop / 2];
    return `M${from} ${bottom}C${from} ${bend} ${to} ${bend} ${to} ${y}`;
  };
  return { H: y + BOX + EDGE, small, wide, middle: EDGE + SMALL / 2, router, at, toVersion };
}

/** A line that traffic takes. Its dots are requests. Without motion the line is thicker instead. */
function Flow({ d, tone, gap, moving }: { d: string; tone: Tone; gap: number | null; moving: boolean }) {
  return (
    <>
      <path d={d} fill="none" className={cn("stroke-[1.5] transition-colors duration-(--dur-short) motion-reduce:stroke-[4]", STROKE[tone])} />
      {gap !== null && (
        <path
          data-dots
          d={d}
          fill="none"
          strokeWidth={6}
          strokeLinecap="round"
          strokeDasharray={`0 ${gap}`}
          className={cn("animate-[flow_linear_infinite] transition-colors duration-(--dur-short) motion-reduce:hidden", STROKE[tone])}
          style={{ ["--gap" as string]: `${gap}px`, animationDuration: `${gap / SPEED}s`, animationPlayState: moving ? "running" : "paused" }}
        />
      )}
    </>
  );
}

export interface Side {
  title: string;
  tone: Tone;
  word: string;
  /** One line of text each. */
  lines: ReactNode[];
  /** True for the version that visitors get. */
  serving: boolean;
  /** Pixels between two dots on the line to it, or null when nothing goes there. */
  gap: number | null;
}

interface PictureProps {
  source: { title: string; lines: ReactNode[] };
  router: ReactNode[];
  sides: Record<Version, Side>;
  /** The tone and the dots of the line into the router, once there is something to show. */
  into: { tone: Tone; gap: number | null } | null;
  moving: boolean;
  /** The picture in words. */
  children: ReactNode;
}

/** A source, the router and two versions, with a line to each. What it all means is up to `Topology` and `ReleasePicture`. */
export function TrafficPicture({ source, router: routerLines, sides, into, moving, children }: PictureProps) {
  const [figure, W] = useWidth<HTMLElement>(640);
  const { H, small, wide, middle, router, at, toVersion } = W < 420 ? narrow(W) : roomy(W);
  const toRouter = `M${EDGE + small} ${middle}H${router}`;
  return (
    <figure ref={figure} className="m-0">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Where the traffic goes" className="h-auto w-full">
        <path d={toRouter} fill="none" strokeWidth={1.5} className="stroke-rule-2" />
        {into && <Flow d={toRouter} tone={into.tone} gap={into.gap} moving={moving} />}
        {VERSIONS.map((v) => (
          <g key={v} data-edge={v} data-active={sides[v].serving}>
            <path d={toVersion(v)} fill="none" strokeWidth={1.5} className="stroke-rule" />
            <g className={cn("transition-opacity duration-(--dur-short)", sides[v].serving || sides[v].gap !== null ? "opacity-100" : "opacity-0")}>
              <Flow d={toVersion(v)} tone={sides[v].serving ? sides[v].tone : "muted"} gap={sides[v].gap} moving={moving} />
            </g>
          </g>
        ))}
        <Box x={EDGE} y={middle - SMALL / 2} width={small} height={SMALL} title={source.title} lines={source.lines} />
        <Box x={router} y={middle - SMALL / 2} width={small} height={SMALL} title="Router" lines={routerLines} />
        {VERSIONS.map((v) => (
          <Box key={v} {...at[v]} width={wide} height={BOX} title={sides[v].title} tone={sides[v].tone} word={sides[v].word} version={v} lines={sides[v].lines} />
        ))}
      </svg>
      <figcaption className="mt-3 min-h-[3lh] text-sm text-ink-2 sm:min-h-[2lh]">{children}</figcaption>
    </figure>
  );
}

/** A measured value inside a line of text in a box. */
export const Measured = ({ children, strong = true }: { children: ReactNode; strong?: boolean }) => <tspan className={cn("num font-outlier", strong ? "fill-ink" : "fill-ink-2")}>{children}</tspan>;

/**
 * Where the traffic goes: a source, the router, and the version that served the window at `upTo`. Everything in it
 * is measured. Nothing moves unless a replay or a live run is going.
 */
export function Topology({ windows, upTo, moving = false }: { windows: WindowRow[]; upTo: number; moving?: boolean }) {
  const w: WindowRow | undefined = windows[upTo];
  const now = w && health(w);
  const gap = w ? dotGap(w.requests, median(windows.map((x) => x.requests))) : null;
  const side = (v: Version): Side => {
    if (w?.version !== v || !now) return { title: v, tone: "muted", word: "No traffic", lines: [], serving: false, gap: null };
    const lines = w.requests > 0 ? [<>p95 <Measured>{formatMs(w.p95_ms)}</Measured></>, <>errors <Measured>{formatPercent(w.error_rate, 1)}</Measured></>] : [];
    return { title: v, ...now, lines, serving: true, gap };
  };
  return (
    <TrafficPicture
      source={{ title: "Traffic", lines: [w ? <Measured strong={false}>{w.requests}</Measured> : null, w ? "requests" : "none yet"] }}
      router={["sends to", w ? <Measured strong={false}>{w.version}</Measured> : "v1"]}
      sides={{ v1: side("v1"), v2: side("v2") }}
      into={now ? { tone: now.tone, gap } : null}
      moving={moving}
    >
      {describeWindow(w)}
    </TrafficPicture>
  );
}

interface BoxProps {
  x: number;
  y: number;
  width: number;
  height: number;
  title: string;
  tone?: Tone;
  word?: string;
  version?: Version;
  /** One line of text each. */
  lines: ReactNode[];
}

function Box({ x, y, width, height, title, tone = "muted", word, version, lines: more }: BoxProps) {
  const lines = [word && <tspan className={TEXT[tone]}>{word}</tspan>, ...more].filter(Boolean);
  const first = y + (height - lines.length * LINE) / 2 + 4;
  return (
    <g data-node={version} data-tone={version && tone}>
      <rect x={x} y={y} width={width} height={height} rx={8} className={cn("transition-colors duration-(--dur-short)", STROKE[tone], BOX_FILL[tone], tone === "muted" ? "stroke-1" : "stroke-2")} />
      <text x={x + 12} y={first} className="fill-ink text-sm font-medium">{title}</text>
      {lines.map((line, i) => (
        <text key={i} x={x + 12} y={first + (i + 1) * LINE} className="fill-muted text-xs">{line}</text>
      ))}
    </g>
  );
}
