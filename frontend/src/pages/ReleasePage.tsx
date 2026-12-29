import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { LiveRoom } from "@/components/release/LiveRoom";
import { Recorded } from "@/components/release/Recorded";
import { Button } from "@/components/ui/Button";
import { ErrorState } from "@/components/ui/DataState";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";
import { announce, handOver } from "@/lib/announce";
import { FIRST, RECORDED } from "@/lib/recording";
import { clock } from "@/lib/release";
import { PLAYBACK, SHOP, useRoom } from "@/lib/room";

/** Counts up once a second, so that waiting looks like waiting and not like a page that is stuck. */
function useSeconds() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, []);
  return seconds;
}

/** The recording goes on under this, so nobody has to look at an empty page for half a minute. */
function Waking() {
  const seconds = useSeconds();
  useEffect(() => announce("Waking the guardian. This can take half a minute."), []);
  return (
    <div className="mb-6 rounded-card border border-rule bg-paper-2 px-4 py-3">
      <p className="font-medium">
        Waking the guardian <span className="num ml-1 font-outlier font-normal" aria-hidden="true">{clock(seconds)}</span>
      </p>
      <p className="mt-0.5 max-w-[80ch] text-sm text-ink-2">It runs on a free server that falls asleep when nobody visits. Waking up usually takes about half a minute, and then this page changes by itself.</p>
    </div>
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

export function ReleasePage() {
  const [params, setParams] = useSearchParams();
  const live = params.get("live") === "1";
  const wanted = params.get("recorded");
  const version = RECORDED.some((o) => o.value === wanted) ? wanted! : FIRST;
  const chosen: Record<string, string> = version === FIRST ? {} : { recorded: version };
  const { query, away, again, lost } = useRoom(live);
  const room = live ? query.data : undefined;

  // The recording and the live room are two pages in all but the address.
  const page = useRef<HTMLDivElement>(null);
  const awake = !!room;
  const was = useRef(awake);
  useEffect(() => {
    if (was.current === awake) return;
    was.current = awake;
    scrollTo(0, 0);
    handOver(page.current!);
    if (awake) announce("The guardian is awake.");
  }, [awake]);

  return (
    <div ref={page}>
      <PageHeader
        title="Release room"
        description="A guardian puts a new version of a shop online for real, and takes it back by itself if it turns bad. An AI explains why and suggests what to do next, and you decide."
        actions={room ? (
          <div className="flex flex-wrap gap-x-5 text-sm">
            {SHOP && !query.isError && <a href={SHOP} target="_blank" rel="noreferrer" className="inline-flex items-center pointer-coarse:h-11">Open the bookshop<span className="visually-hidden">, in a new tab</span></a>}
            <Link to={{ search: new URLSearchParams(chosen).toString() }} className="inline-flex items-center pointer-coarse:h-11">Watch a recording</Link>
          </div>
        ) : !live && (
          <Button variant="primary" onClick={(e) => { handOver(e.currentTarget); setParams({ ...chosen, live: "1" }); }}>Try it live</Button>
        )}
      />
      {room ? (
        <>
          {PLAYBACK && <p className="mb-5 max-w-[80ch] text-sm text-ink-2">Sample mode: recorded releases, played about fifteen times faster.</p>}
          {query.isError && (away ? <OutOfSight /> : <p role="alert" className="mb-5 flex flex-wrap items-center gap-x-3 gap-y-2 text-bad">I lost sight of the guardian, and stopped trying. What you see may be out of date.<Button onClick={again}>Try again</Button></p>)}
          {/* It stays in its place while the guardian comes and goes, or what was typed and chosen would be lost. */}
          <LiveRoom room={room} lost={lost} first={version} />
        </>
      ) : (
        <>
          {live && (query.isPending || away || query.isFetching ? <Waking /> : (
            <div className="mb-6">
              <Panel title="No live release right now"><ErrorState error={query.error!} onRetry={again} /></Panel>
            </div>
          ))}
          <Recorded version={version} onVersion={(v) => setParams((now) => ({ ...Object.fromEntries(now), recorded: v }), { replace: true })} />
        </>
      )}
    </div>
  );
}
