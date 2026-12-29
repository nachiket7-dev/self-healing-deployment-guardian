import type { ReactNode } from "react";

import { StateStrip } from "@/components/charts/StateStrip";
import { ReleaseBadge, type ReleaseNow } from "@/components/ui/Badge";
import { Panel } from "@/components/ui/Panel";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/Table";
import { formatMs } from "@/lib/format";
import { describeRelease, isGoing, versionOf, type CheckSide, type Release, type ReleaseCheck } from "@/lib/release";
import { Decisions, type Linked } from "./Decisions";
import { ReleasePicture } from "./ReleasePicture";
import { Thread } from "./Thread";
import { WhatWasWrong } from "./WhatWasWrong";

interface Props {
  release: Release;
  /** How many checks a good version has to pass. */
  watch: number;
  /** Whether the reader started it. */
  mine?: boolean;
  now?: ReleaseNow;
  /** False while a recording is paused. */
  moving?: boolean;
  /** What a person has to answer now. */
  question?: ReactNode;
  /** The release whose suggestion led to this one, and the one that this one's led to. */
  before?: Linked;
  next?: Linked;
  children?: ReactNode;
}

/** One release: how it stands, where visitors go, and everything that was said. Going on, over, or a recording. */
export function ReleaseView({ release: r, watch, mine, now, moving, question, before, next, children }: Props) {
  const learned = r.windows.filter((w) => !w.judged).length;
  const strip = r.windows.map((w) => ({ idx: w.idx, version: versionOf(r, w.serving), action: w.state === "rollback" ? ("rollback" as const) : ("none" as const), state_after: w.state }));
  const watching = r.phase === "watching" || r.phase === "learning";
  return (
    <div>
      <div className="grid gap-6 lg:grid-cols-2 lg:grid-rows-[auto_1fr] lg:items-start">
        <Panel className="min-w-0">
          <div role="group" aria-label="How it stands">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <h2 className="num max-w-none">{`Release ${r.version}, ${r.title.toLowerCase()}`}</h2>
              <ReleaseBadge outcome={isGoing(r) ? null : r.outcome} now={now} />
            </div>
            <p className="mt-3 mb-5 min-h-[2lh] max-w-[60ch] text-lg">{describeRelease(r, watch, mine)}</p>
          </div>
          {question}
          <ReleasePicture release={r} moving={moving} />
          {strip.length > 0 && (
            <>
              <h3 className="mt-5 mb-2">State after each check</h3>
              <StateStrip windows={strip} upTo={strip.length - 1} total={watching ? learned + watch : strip.length} noun="check" />
            </>
          )}
        </Panel>
        <Panel title="What happened" className="min-w-0 lg:row-span-2">
          <Thread entries={r.thread} facts={r.facts} you={mine ? "You" : "A person"} />
        </Panel>
        <div className="min-w-0 space-y-6">
          <WhatWasWrong release={r} />
          {children}
          <Decisions decided={r.decided} mine={mine} before={before} next={next} />
        </div>
      </div>
      {r.windows.length > 0 && <Checks release={r} />}
    </div>
  );
}

/** A version that was not asked has no result, which is not the same as no failures. */
const failures = (s: CheckSide) => (s.requests > 0 ? `${s.errors} of ${s.requests}` : "Not asked");
const speed = (s: CheckSide) => (s.requests > 0 ? formatMs(s.p95_ms) : "");
/** A bad check can look fine on average. Then the address that had trouble is the reason. */
const verdict = (w: ReleaseCheck) => (w.judged ? [{ healthy: "Good", breach: "Bad", no_data: "Too few" }[w.verdict], ...w.trouble.map((t) => t.route)].join(", ") : "Learning");

function Checks({ release: r }: { release: Release }) {
  const [old, next] = [r.from_version, r.version];
  return (
    <details className="mt-6 rounded-card border border-rule bg-paper-2">
      <summary className="cursor-pointer px-4 py-3 text-ink">Every check, with what both versions answered</summary>
      <div className="px-4 pb-4">
        <Table stack={false} caption="Every check, with failures and speed of both versions">
          <THead>
            <TR>
              <TH>Check</TH>
              <TH>Visitors on</TH>
              <TH className="text-right">{old} failed</TH>
              <TH className="text-right">{next} failed</TH>
              <TH className="text-right">{old} p95</TH>
              <TH className="text-right">{next} p95</TH>
              <TH>Verdict</TH>
            </TR>
          </THead>
          <TBody>
            {r.windows.map((w) => (
              <TR key={w.idx} data-part="row">
                <TD head className="num font-outlier">{w.idx}</TD>
                <TD className="num font-outlier text-ink-2">{versionOf(r, w.serving)}</TD>
                <TD className="num text-right font-outlier">{failures(w.sides.v1)}</TD>
                <TD className="num text-right font-outlier">{failures(w.sides.v2)}</TD>
                <TD className="num text-right font-outlier">{speed(w.sides.v1)}</TD>
                <TD className="num text-right font-outlier">{speed(w.sides.v2)}</TD>
                <TD className={w.judged && w.verdict === "breach" ? "text-bad" : "text-ink-2"}>{verdict(w)}</TD>
              </TR>
            ))}
          </TBody>
        </Table>
      </div>
    </details>
  );
}
