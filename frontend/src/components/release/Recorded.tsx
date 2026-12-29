import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { DataState, ErrorState } from "@/components/ui/DataState";
import { SelectField } from "@/components/ui/Field";
import { Panel } from "@/components/ui/Panel";
import { ReplayControls } from "@/components/ui/ReplayControls";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { handOver } from "@/lib/announce";
import { formatDay } from "@/lib/format";
import { RECORDED, loadRecorded, momentOf, secondsOf, type Recording } from "@/lib/recording";
import { clock, describeRelease, type Release } from "@/lib/release";
import { useSpoken } from "@/lib/spoken";
import { useLinkTo } from "@/lib/useUrlState";
import { Open, type Linked } from "./Decisions";
import { ReleaseView } from "./ReleaseView";
import { Thread } from "./Thread";

/** What everyone sees first: a real release from the past, with nothing to wait for and no server to wake. */
export function Recorded({ version, onVersion }: { version: string; onVersion: (version: string) => void }) {
  const query = useQuery({ queryKey: ["recording", version], queryFn: () => loadRecorded(version), staleTime: Infinity, placeholderData: keepPreviousData });
  if (query.isError) return <Panel title="Recorded releases"><ErrorState error={query.error} onRetry={() => query.refetch()} /></Panel>;
  return (
    <DataState query={query} skeleton={<SkeletonRows rows={8} label="Loading a recorded release" />}>
      {(recording) => <Player recording={recording} choose={<SelectField label="Recording" name="recorded" options={RECORDED} value={version} onChange={(e) => onVersion(e.target.value)} />} />}
    </DataState>
  );
}

/** What was suggested then, and what became of it. In the live room this is where the two buttons are. */
export function Advice({ release: r, next }: { release: Pick<Release, "from_version" | "suggestion">; next?: Linked }) {
  const { suggestion: s } = r;
  if (!s) return null;
  const stay = `stay on ${r.from_version}`;
  const [advised, other] = s.advice === "stay" ? [stay, s.step] : [s.step, stay];
  const done = { yes: s.step, no: stay, expired: null }[s.answer ?? "expired"];
  return (
    <div className="mb-6">
      <p className="max-w-[60ch] break-words">
        {s.who === "helper" ? "The helper, an AI," : "The guardian"} suggested to {advised}
        {done && (done === advised ? ", and that is what was done" : `, but the answer was to ${other}`)}.
      </p>
      {next && <Open {...next} />}
    </div>
  );
}

const PLAY_MS = 16_000; // about as long as one recording takes
/** A moment stays in step with the real one, but long waits are cut short, and nothing is gone before it can be read. */
const staysFor = (recording: Recording, i: number) => Math.min(Math.max(((recording.frames[i + 1].at_s - recording.frames[i].at_s) * PLAY_MS) / secondsOf(recording), 500), 2000);
const holdsStill = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

function Player({ recording, choose }: { recording: Recording; choose: ReactNode }) {
  const { frames } = recording;
  const end = frames.length - 1;
  const begin = () => ({ recording, at: holdsStill() ? end : 0, playing: !holdsStill(), aloud: false });
  const [state, setState] = useState(begin);
  const now = state.recording === recording ? state : begin();
  if (now !== state) setState(now); // another recording was chosen
  const { at, playing, aloud } = now;
  const seconds = frames[at].at_s;
  const release = useMemo(() => momentOf(recording, seconds), [recording, seconds]);
  const watch = recording.room.watch_windows;
  useSpoken(release, watch, { aloud }); // only once somebody pressed play: it also starts by itself
  const linkTo = useLinkTo("recorded");
  const open = (version?: string) => (RECORDED.some((o) => o.value === version) ? { to: linkTo(version!), version: version! } : undefined);
  const next = release.suggestion?.led_to ? open(release.suggestion.version) : undefined;

  useEffect(() => {
    if (!playing) return;
    const timer = setTimeout(() => setState((s) => ({ ...s, at: at + 1, playing: at + 1 < end })), staysFor(recording, at));
    return () => clearTimeout(timer);
  }, [playing, at, end, recording]);

  // Another one was opened with a link, which is gone now. One that was chosen from the list leaves the reader there.
  const section = useRef<HTMLElement>(null);
  const opened = useRef(recording);
  useEffect(() => {
    if (opened.current === recording) return;
    opened.current = recording;
    if (document.activeElement !== document.body) return;
    handOver(section.current!);
    scrollTo(0, 0);
  }, [recording]);

  return (
    <section ref={section} aria-label="Recorded release">
      <div className="mb-5 flex flex-wrap items-center gap-x-4 gap-y-3">
        {choose}
        <ReplayControls
          label="Time"
          at={at}
          end={end}
          place={`${clock(seconds)}/${clock(secondsOf(recording))}`}
          spoken={`${clock(seconds)}. ${describeRelease(release, watch)}`}
          playing={playing}
          onPlay={() => setState({ ...now, aloud: !playing, playing: !playing, at: !playing && at === end ? 0 : at })}
          onMove={(to) => setState({ ...now, aloud: false, playing: false, at: to })}
        />
        <p className="text-sm text-muted">From {formatDay(recording.release.started_at)}, played faster.</p>
      </div>
      <ReleaseView
        release={release}
        watch={watch}
        now="recorded"
        moving={playing}
        question={<Advice release={release} next={next} />}
        before={open(release.after?.version)}
        next={next}
      >
        {at === end && (
          <Panel title="Questions about this release" description="These were asked then, and this is what the helper answered. It can be wrong. In a live release you can ask your own.">
            <ul className="m-0 list-none space-y-1 p-0">
              {recording.answers.map(([question, answer]) => (
                <li key={question.text}>
                  <details>
                    <summary className="inline-flex cursor-pointer items-center py-1 text-ink-2 underline underline-offset-4 pointer-coarse:min-h-11">{question.text}</summary>
                    <div className="mt-1 mb-3 pl-1"><Thread entries={[{ ...answer, at_s: undefined }]} facts={recording.release.facts} /></div>
                  </details>
                </li>
              ))}
            </ul>
          </Panel>
        )}
      </ReleaseView>
    </section>
  );
}
