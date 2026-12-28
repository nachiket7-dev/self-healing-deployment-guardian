import { Badge } from "@/components/ui/Badge";
import { Panel } from "@/components/ui/Panel";
import type { Release } from "@/lib/release";
import { compare, type Compared } from "@/lib/truth";

/** The truth about a release, beside what the guardian, the rules and the helper made of it. */
export function Judged({ found }: { found: Compared }) {
  const rows = [
    { who: "Guardian", ...found.guardian },
    { who: "Fixed rules", ...found.rules },
    ...(found.helper ? [{ who: "Helper, an AI", text: found.helper, right: null }] : []),
  ];
  return (
    <>
      <p className="max-w-[65ch]">{found.truth}</p>
      <dl className="mt-4 divide-y divide-rule border-y border-rule">
        {rows.map((row) => (
          <div key={row.who} data-part="judged" className="grid grid-cols-[6.5rem_minmax(0,1fr)_auto] items-start gap-x-3 py-2.5">
            <dt className="text-sm leading-6 text-muted">{row.who}</dt>
            <dd className="m-0 text-ink-2">{row.text}</dd>
            {row.right !== null && <dd className="m-0"><Badge tone={row.right ? "ok" : "bad"}>{row.right ? "Right" : "Wrong"}</Badge></dd>}
          </div>
        ))}
      </dl>
      <p className="mt-3 max-w-[65ch] text-sm text-muted">The guardian and the helper are never told this. It was written down when the release was made.</p>
    </>
  );
}

/** Only for a release that is over: before that it would give the end away. */
export function WhatWasWrong({ release }: { release: Release }) {
  const found = compare(release);
  return found && <Panel title="What was really wrong"><Judged found={found} /></Panel>;
}
