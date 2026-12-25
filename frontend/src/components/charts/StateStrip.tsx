import { cn } from "@/lib/cn";
import { STATE_LABEL, windowState } from "@/lib/format";
import type { GuardState, WindowRow } from "@/lib/types";

const CELL: Record<GuardState, string> = {
  healthy: "bg-ok-soft",
  suspect: "bg-accent",
  rollback: "bg-bad",
  verifying: "bg-cool",
  resolved: "bg-ok",
  unresolved: "border-2 border-bad bg-bad-soft",
};
const ORDER: GuardState[] = ["healthy", "suspect", "rollback", "verifying", "resolved", "unresolved"];

/** One cell per window: which version served it, and what the guardian did. On phones the version is named only where it changes. */
export function StateStrip({ windows, upTo, total = windows.length }: { windows: WindowRow[]; upTo: number; /** Cells to draw, for a run with windows still to come. */ total?: number }) {
  const toCome = Array.from({ length: Math.max(0, total - windows.length) }, (_, i) => windows.length + i);
  return (
    <div>
      <ol className="m-0 flex list-none gap-0.5 p-0" aria-label="State after each window">
        {windows.map((w, i) => {
          const shown = w.idx <= upTo;
          const state = windowState(w);
          const sameVersion = i > 0 && windows[i - 1].version === w.version;
          return (
            <li key={w.idx} className="min-w-0 flex-1" title={shown ? `Window ${w.idx}: ${w.version}, ${STATE_LABEL[state]}` : `Window ${w.idx}: not reached yet`}>
              <div className={cn("num h-4 font-outlier text-xs whitespace-nowrap text-muted sm:text-center", sameVersion && "max-sm:invisible")}>{shown ? w.version : ""}</div>
              <div className={cn("mt-0.5 h-6 rounded-[3px]", shown ? CELL[state] : "bg-paper-3")} />
              <span className="visually-hidden">{shown ? `Window ${w.idx}, ${w.version}, ${STATE_LABEL[state]}` : "Not reached yet"}</span>
            </li>
          );
        })}
        {toCome.map((idx) => (
          <li key={idx} className="min-w-0 flex-1" title={`Window ${idx}: not reached yet`}>
            <div className="h-4" />
            <div className="mt-0.5 h-6 rounded-[3px] bg-paper-3" />
            <span className="visually-hidden">Not reached yet</span>
          </li>
        ))}
      </ol>
      <ul className="m-0 mt-3 flex list-none flex-wrap gap-x-4 gap-y-1 p-0 text-sm text-ink-2">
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
