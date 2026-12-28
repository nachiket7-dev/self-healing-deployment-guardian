import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState, type ReactNode } from "react";

import { DataState, ErrorState } from "@/components/ui/DataState";
import { SelectField } from "@/components/ui/Field";
import { Panel } from "@/components/ui/Panel";
import { ReplayControls } from "@/components/ui/ReplayControls";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { formatDay } from "@/lib/format";
import { RECORDED, loadRecorded, momentOf, secondsOf, type Recording } from "@/lib/recording";
import { clock, describeRelease } from "@/lib/release";
import { useSpoken } from "@/lib/spoken";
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

  useEffect(() => {
    if (!playing) return;
    const timer = setTimeout(() => setState((s) => ({ ...s, at: at + 1, playing: at + 1 < end })), staysFor(recording, at));
    return () => clearTimeout(timer);
  }, [playing, at, end, recording]);

  return (
    <section aria-label="Recorded release">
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
      <ReleaseView release={release} watch={watch} now="recorded" moving={playing}>
        {at === end && (
          <Panel title="Questions about this release" description="These were asked then, and this is what the helper answered. In a live release you can ask your own.">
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
