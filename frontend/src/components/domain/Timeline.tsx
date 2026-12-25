import { cn } from "@/lib/cn";
import { formatSeconds } from "@/lib/format";
import type { TimelineEvent } from "@/lib/types";

const DOT: Record<string, string> = {
  deployed: "bg-cool",
  fault_started: "bg-bad",
  unusual_traffic: "bg-muted",
  suspect: "bg-accent",
  no_signal: "bg-muted",
  cleared: "bg-ok",
  rollback_decided: "bg-bad",
  rolled_back: "bg-bad",
  resolved: "bg-ok",
  unresolved: "bg-bad",
};

/**
 * The incident timeline. Every entry says why it happened. Wording says "ground truth" for what only
 * the simulator knew, and never claims a root cause: this is a record of what happened in what order.
 */
export function Timeline({ events }: { events: TimelineEvent[] }) {
  return (
    <ol className="m-0 list-none border-l border-rule-2 p-0 pl-5">
      {events.map((e) => (
        <li key={e.seq} className="relative pb-5 last:pb-0">
          <span aria-hidden="true" className={cn("absolute top-1.5 -left-[25px] size-2 rounded-full", DOT[e.kind] ?? "bg-muted")} />
          <p className="text-ink">{e.label}</p>
          <p className="text-sm text-muted">
            <span className="num font-outlier">{formatSeconds(e.t_s)}</span> into the run, window <span className="num font-outlier">{e.window_index}</span>
          </p>
          {e.reason && <p className="mt-0.5 text-sm text-ink-2">{e.reason}</p>}
        </li>
      ))}
    </ol>
  );
}
