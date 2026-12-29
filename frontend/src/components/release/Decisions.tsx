import { Link, type To } from "react-router-dom";

import { Panel } from "@/components/ui/Panel";
import { clock, type Decided } from "@/lib/release";

/** Another release, one press away. */
export interface Linked {
  to: To;
  version: string;
}

interface Props {
  /** Missing if an older guardian ran the release, which did not write this down. */
  decided?: Decided[];
  /** Whether the reader started the release. */
  mine?: boolean;
  /** The release whose suggestion led to this one, under the first step, and the one that a yes started, under the last. */
  before?: Linked;
  next?: Linked;
}

export const Open = ({ to, version }: Linked) => (
  <Link to={to} className="mt-1 inline-flex items-center text-sm text-ink-2 underline underline-offset-4 pointer-coarse:h-11">Open release {version}</Link>
);

/** The short record of a release, step by step. No name and no address is kept, and an AI is never in it. */
export function DecisionList({ decided = [], mine, before, next }: Props) {
  const name = (who: Decided["who"]) => (who === "guardian" ? "Guardian" : mine && who === decided[0].who ? "You" : who === "owner" ? "The owner" : "A visitor");
  return (
    <>
      <ol className="m-0 list-none divide-y divide-rule border-b border-rule p-0">
        {decided.map((d, i) => (
          <li key={i} data-part="decided" className="grid grid-cols-[6.5rem_minmax(0,1fr)] gap-x-3 py-2.5 first:pt-0">
            <p className="text-sm leading-6 text-muted">
              {name(d.who)}
              <span className="num block font-outlier">{clock(d.at_s)}</span>
            </p>
            <div className="min-w-0">
              <p className="break-words text-ink">{d.what}</p>
              {d.why && <p className="mt-0.5 max-w-[60ch] text-sm break-words text-muted">{d.why}</p>}
              {i === 0 && before && <Open {...before} />}
              {i === decided.length - 1 && next && <Open {...next} />}
            </div>
          </li>
        ))}
      </ol>
      <p className="mt-3 max-w-[65ch] text-sm text-muted">The guardian decides by fixed rules. The helper, an AI, explains and suggests, and decides nothing.</p>
    </>
  );
}

export const Decisions = (props: Props) => !!props.decided?.length && <Panel title="Who decided what"><DecisionList {...props} /></Panel>;
