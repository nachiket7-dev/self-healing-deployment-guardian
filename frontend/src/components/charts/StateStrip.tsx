import { cn } from "@/lib/cn";
import { STATE_LABEL, windowState } from "@/lib/format";
import type { GuardState, WindowRow } from "@/lib/types";
import { cellAt, focusAlong, type OnFocus } from "./focus";

const CELL: Record<GuardState, string> = {
  healthy: "bg-ok-soft",
  suspect: "bg-accent",
  rollback: "bg-bad",
  verifying: "bg-cool",
  resolved: "bg-ok",
  unresolved: "border-2 border-bad bg-bad-soft",
};
const GAP = 2; // pixels between cells, the same as gap-0.5
const ORDER: GuardState[] = ["healthy", "suspect", "rollback", "verifying", "resolved", "unresolved"];

/** What one cell needs to know. The version may have any name. */
export type StripWindow = Pick<WindowRow, "idx" | "action" | "state_after"> & { version: string };

interface Props {
  windows: StripWindow[];
  /** What one cell stands for, in a word. */
  noun?: string;
  upTo: number;
  /** Cells to draw, for a run with windows still to come. */
  total?: number;
  /** The window to mark. */
  focus?: number | null;
  onFocus?: OnFocus;
}

/** One cell per window: which version served it, and what the guardian did. Where cells are narrow the version is named only where it changes. */
export function StateStrip({ windows, upTo, total = windows.length, focus = null, onFocus, noun = "window" }: Props) {
  const cells = Math.max(total, windows.length);
  const Noun = noun[0].toUpperCase() + noun.slice(1);
  const later = cells - Math.min(upTo + 1, windows.length);
  return (
    <div className="@container">
      <ol
        className="m-0 flex touch-pan-y list-none gap-0.5 p-0"
        aria-label={`State after each ${noun}`}
        {...focusAlong((x, width) => {
          const i = cellAt(x, width, cells);
          return i !== null && i <= upTo ? i : null;
        }, onFocus)}
      >
        {windows.slice(0, upTo + 1).map((w, i) => {
          const state = windowState(w);
          const marked = w.idx === focus;
          const sameVersion = i > 0 && windows[i - 1].version === w.version;
          return (
            <li key={w.idx} data-part="cell" data-window={w.idx} data-focus={marked} className="min-w-0 flex-1">
              <div aria-hidden="true" title={`${Noun} ${w.idx}: ${w.version}, ${STATE_LABEL[state]}`}>
                <div className={cn("num h-4 font-outlier text-xs whitespace-nowrap @xl:text-center", marked ? "text-ink" : "text-muted", sameVersion && "@max-xl:invisible")}>{w.version}</div>
                <div className={cn("mt-0.5 h-6 rounded-[3px]", CELL[state], marked && "outline-2 outline-offset-1 outline-ink")} />
              </div>
              <span className="visually-hidden">{`${Noun} ${w.idx}, ${w.version}, ${STATE_LABEL[state]}`}</span>
            </li>
          );
        })}
        {later > 0 && (
          // One item for all of them, drawn as many cells, so a screen reader does not read the same line for each.
          <li data-part="later" className="flex min-w-0 gap-0.5" style={{ flex: `${later} 0 ${(later - 1) * GAP}px` }}>
            {Array.from({ length: later }, (_, i) => (
              <div key={i} aria-hidden="true" title={`${Noun} ${cells - later + i}: not reached yet`} className="mt-4.5 h-6 min-w-0 flex-1 rounded-[3px] bg-paper-3" />
            ))}
            <span className="visually-hidden">{`${later} ${noun}${later === 1 ? "" : "s"} not reached yet`}</span>
          </li>
        )}
      </ol>
      <ul aria-label="Colours of the states" className="m-0 mt-3 flex list-none flex-wrap gap-x-4 gap-y-1 p-0 text-sm text-ink-2">
        {ORDER.map((s) => (
          <li key={s} className="inline-flex items-center gap-1.5">
            <span aria-hidden="true" className={cn("inline-block size-3 rounded-[3px]", CELL[s])} />
            {STATE_LABEL[s]}
          </li>
        ))}
      </ul>
    </div>
  );
}
