import { useEffect, useRef, useState } from "react";

import { StateStrip } from "@/components/charts/StateStrip";
import { AskBox, KeyField, StartRelease } from "@/components/release/ReleaseForms";
import { ReleasePicture } from "@/components/release/ReleasePicture";
import { Thread } from "@/components/release/Thread";
import { ReleaseBadge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { DataState, EmptyState } from "@/components/ui/DataState";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/Table";
import { announce, handOver } from "@/lib/announce";
import { ApiError } from "@/lib/api";
import { formatMs } from "@/lib/format";
import { clock, describeRelease, isGoing, versionOf, type CheckSide, type Release, type Room } from "@/lib/release";
import { PLAYBACK, SHOP, isAway, useAsk, useRoom, useStartRelease } from "@/lib/room";
import { useUrlState } from "@/lib/useUrlState";

/** Counts up once a second, so that waiting looks like waiting and not like a page that is stuck. */
function useSeconds() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, []);
  return seconds;
}

function Waking() {
  const seconds = useSeconds();
  return (
    <Panel title="Waking the guardian">
      <p className="mb-4 max-w-[65ch] text-ink-2">
        It runs on a free server that falls asleep when nobody visits. Waking up usually takes about half a minute.{" "}
        <span className="num font-outlier" aria-hidden="true">{clock(seconds)}</span>
      </p>
      <SkeletonRows rows={4} label="Waking the guardian. This can take half a minute." />
    </Panel>
  );
}

function OutOfSight() {
  const seconds = useSeconds();
  return (
    <p role="alert" className="mb-5 max-w-[80ch] text-bad">
      I cannot see the guardian right now. What you see is from <span className="num font-outlier" aria-hidden="true">{seconds} s</span> ago or more. I keep trying.
    </p>
  );
}

/** Says aloud what a person sees happen: each thing the guardian or the helper has finished saying. */
function useSpoken(release: Release | null) {
  const heard = useRef<{ id?: number; seqs: Set<number> }>({ seqs: new Set() });
  useEffect(() => {
    if (!release) return;
    const first = heard.current.id !== release.id;
    if (first) heard.current = { id: release.id, seqs: new Set() };
    const fresh = release.thread.filter((e) => !e.pending && !heard.current.seqs.has(e.seq));
    fresh.forEach((e) => heard.current.seqs.add(e.seq));
    const say = fresh.filter((e) => e.who !== "you").map((e) => e.text);
    if (say.length > 0 && !(first && !isGoing(release))) announce(say.join(" ")); // not a whole old release on arriving
  }, [release]);
}

function ReleaseView({ release: r, watch, children }: { release: Release; watch: number; children: React.ReactNode }) {
  const learned = r.windows.filter((w) => !w.judged).length;
  const strip = r.windows.map((w) => ({ idx: w.idx, version: versionOf(r, w.serving), action: w.state === "rollback" ? ("rollback" as const) : ("none" as const), state_after: w.state }));
  const watching = r.phase === "watching" || r.phase === "learning";
  return (
    <div className="grid gap-6 lg:grid-cols-2 lg:items-start">
      <Panel className="min-w-0 lg:sticky lg:top-20">
        <div role="group" aria-label="How it stands">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h2 className="num">{`Release ${r.version}, ${r.title.toLowerCase()}`}</h2>
            <ReleaseBadge outcome={isGoing(r) ? null : r.outcome} />
          </div>
          <p className="mt-3 mb-5 min-h-[2lh] max-w-[60ch] text-lg">{describeRelease(r, watch)}</p>
        </div>
        <ReleasePicture release={r} />
        {strip.length > 0 && (
          <>
            <h3 className="mt-5 mb-2">State after each check</h3>
            <StateStrip windows={strip} upTo={strip.length - 1} total={watching ? learned + watch : strip.length} noun="check" />
          </>
        )}
      </Panel>
      <div className="min-w-0 space-y-6">
        <Panel title="What happened">
          <Thread entries={r.thread} facts={r.facts} />
        </Panel>
        {children}
      </div>
    </div>
  );
}

/** A version that was not asked has no result, which is not the same as no failures. */
const failures = (s: CheckSide) => (s.requests > 0 ? `${s.errors} of ${s.requests}` : "Not asked");
const speed = (s: CheckSide) => (s.requests > 0 ? formatMs(s.p95_ms) : "");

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
                <TD className={w.judged && w.verdict === "breach" ? "text-bad" : "text-ink-2"}>{w.judged ? { healthy: "Good", breach: "Bad", no_data: "Too few" }[w.verdict] : "Learning"}</TD>
              </TR>
            ))}
          </TBody>
        </Table>
      </div>
    </details>
  );
}

const QUESTIONS: Record<string, string[]> = {
  taken_back: ["Why did only some books fail?", "What else did this release change?", "Please roll it back now"],
  good: ["What did this release change?"],
};

function RoomView({ room, lost }: { room: Room; lost: Release | null }) {
  const [key, setKey] = useState("");
  const [again, setAgain] = useState(false); // the form for the next release, while the last one is still on the page
  const start = useStartRelease();
  const ask = useAsk();
  const r = room.release;
  useSpoken(r);

  const refused = (e: Error | null) => (e instanceof ApiError && e.status === 401 ? e : null);
  const failed = start.error && (isAway(start.error) ? { text: "The guardian had fallen asleep. Press start again once it is awake.", key: false } : { text: start.error.message, key: !!refused(start.error) });
  const changeKey = (value: string) => {
    setKey(value);
    if (refused(start.error)) start.reset();
    if (refused(ask.error)) ask.reset();
  };
  const form = (
    <Panel title={r ? "Next release" : `${room.app.name}, version ${room.app.serving} is serving`} description={r ? undefined : room.app.about}>
      <StartRelease
        offers={room.releases}
        busy={start.isPending}
        keyField={{ value: key, onChange: changeKey }}
        error={failed || undefined}
        onStart={(version) => start.mutate({ version, key }, { onSuccess: () => setAgain(false) })}
      />
    </Panel>
  );

  // The form goes away when the release starts, and the focus with it. Hand it to the page.
  const content = useRef<HTMLDivElement>(null);
  const id = r?.id;
  const seen = useRef(id);
  useEffect(() => {
    if (seen.current !== id && content.current) handOver(content.current);
    seen.current = id;
  }, [id]);

  const busy = ask.isPending || !!r?.thread.some((e) => e.who === "helper" && e.pending);
  return (
    <div ref={content} className="space-y-6">
      {lost && (
        <p role="alert" className="max-w-[80ch] text-bad">
          The guardian was restarted in the middle of release {lost.version}, so that release was interrupted and has no result. Visitors are on {room.app.serving}.
        </p>
      )}
      {(!r || again) && !isGoing(r) && form}
      {r && (
        <div>
          <ReleaseView release={r} watch={room.watch_windows}>
            <Panel>
              <AskBox going={isGoing(r)} busy={busy} suggested={QUESTIONS[r.outcome ?? ""] ?? []} error={ask.error && !refused(ask.error) ? ask.error.message : undefined} onAsk={(text) => ask.mutate({ id: r.id, text, key })}>
                {(!key || refused(ask.error)) && !again && <KeyField value={key} onChange={changeKey} error={refused(ask.error)?.message} />}
              </AskBox>
            </Panel>
            {!isGoing(r) && !again && (
              <Button variant="primary" onClick={() => { setAgain(true); handOver(content.current!); scrollTo({ top: 0 }); }}>
                New release
              </Button>
            )}
          </ReleaseView>
          {r.windows.length > 0 && <Checks release={r} />}
        </div>
      )}
    </div>
  );
}

/** An error is drawn in a panel of its own, like everywhere else. The room brings its own panels. */
const Unanswered = ({ when, children }: { when: boolean; children: React.ReactNode }) => (when ? <Panel title="The guardian did not answer">{children}</Panel> : children);

export function ReleasePage() {
  const [live, setLive] = useUrlState("live");
  const { query, away, again, lost } = useRoom(live === "1");
  const waiting = query.data === undefined && (query.isPending || away || query.isFetching);
  return (
    <>
      <PageHeader
        title="Release room"
        description="Put a new version of a small bookshop online for real. The guardian watches it, and goes back by itself if it turns bad."
        actions={SHOP && query.data && !query.isError ? <a href={SHOP} target="_blank" rel="noreferrer" className="inline-flex items-center text-sm pointer-coarse:h-11">Open the bookshop in a new tab</a> : undefined}
      />
      {PLAYBACK && <p className="mb-5 max-w-[80ch] text-sm text-ink-2">Sample mode: recorded releases, played about fifteen times faster. Any key works.</p>}
      {live !== "1" ? (
        <Panel title="Live releases">
          <EmptyState
            title="The guardian is only woken when you ask"
            body="It and the bookshop run on free servers that sleep when nobody visits."
            action={<Button variant="primary" onClick={() => setLive("1")}>Try it live</Button>}
          />
        </Panel>
      ) : waiting ? (
        <Waking />
      ) : query.data !== undefined && query.isError ? (
        <>
          {away ? <OutOfSight /> : <p role="alert" className="mb-5 flex flex-wrap items-center gap-x-3 gap-y-2 text-bad">I lost sight of the guardian, and stopped trying. What you see may be out of date.<Button onClick={again}>Try again</Button></p>}
          <RoomView room={query.data} lost={lost} />
        </>
      ) : (
        <Unanswered when={query.isError}>
          <DataState query={{ ...query, refetch: again } as unknown as typeof query}>{(room) => <RoomView room={room} lost={lost} />}</DataState>
        </Unanswered>
      )}
    </>
  );
}
