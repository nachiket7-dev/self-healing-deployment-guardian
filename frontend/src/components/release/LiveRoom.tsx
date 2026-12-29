import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/Button";
import { DataState, ErrorState } from "@/components/ui/DataState";
import { Panel } from "@/components/ui/Panel";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { announce, handOver } from "@/lib/announce";
import { ApiError } from "@/lib/api";
import { isGoing, type Release, type Room } from "@/lib/release";
import { isAway, isMine, useAnswer, useAsk, useDecide, usePast, useStartRelease } from "@/lib/room";
import { useSpoken } from "@/lib/spoken";
import { useLinkTo, useUrlState } from "@/lib/useUrlState";
import { PastReleases } from "./PastReleases";
import { AskBox, KeepQuestion, KeyField, NextStep, StartRelease, WithoutAnswer } from "./ReleaseForms";
import { ReleaseView } from "./ReleaseView";
import { Thread, type Said } from "./Thread";

/**
 * The key lifts a limit, so the page asks for it once one is reached, and at no other time. The field then stays, or it
 * would go away while somebody types in it.
 */
function useKey(sent: { error: Error | null; reset: () => void }, limited = false) {
  const [key, setKey] = useState("");
  const [asked, setAsked] = useState(limited);
  const status = sent.error instanceof ApiError ? sent.error.status : null;
  if (!asked && (limited || status === 429)) setAsked(true);
  const wrong = status === 401 ? sent.error!.message : undefined;
  const change = (value: string) => {
    setKey(value);
    if (wrong) sent.reset();
  };
  return { key, field: asked && <KeyField value={key} onChange={change} error={wrong} />, problem: wrong ? null : sent.error };
}

const QUESTIONS: Record<string, string[]> = {
  taken_back: ["Why did only some books fail?", "What else did this release change?", "Please roll it back now"],
  never_served: ["Why did it not start?", "What should I change to make it start?"],
  kept: ["What did this release change?"],
  good: ["What did this release change?"],
};

/** A conversation with the helper about one release. Nobody else sees it, and it is gone when the page is. */
function Ask({ release: r }: { release: Release }) {
  const [said, setSaid] = useState<Said[]>([]);
  const ask = useAsk();
  const { key, field, problem } = useKey(ask);
  const going = isGoing(r);
  const question = (text: string): Said => ({ who: "you", text, kind: "question", facts: [] });
  const reading: Said[] = ask.isPending ? [question(ask.variables.text), { who: going ? "guardian" : "helper", text: "I am reading the record.", kind: "quiet", facts: [], pending: true }] : [];
  const send = async (text: string) => {
    const reply = await ask.mutateAsync({ id: r.id, text, key });
    setSaid((before) => [...before, question(text), reply]);
    announce(reply.text);
  };
  return (
    <Panel title="Ask about this release">
      {said.length + reading.length > 0 && <div className="mb-6"><Thread entries={[...said, ...reading]} facts={r.facts} /></div>}
      <AskBox going={going} busy={ask.isPending} suggested={QUESTIONS[r.outcome ?? ""] ?? []} error={problem?.message} onAsk={send}>
        {field}
      </AskBox>
    </Panel>
  );
}

/** Whether this visitor can still answer what was suggested after a release. Only the last one counts. */
const isOpen = (r: Release | null) => !!r?.suggestion && !r.suggestion.answer && !isGoing(r) && isMine(r);

/** What was suggested, with its two answers. A yes leads to the release that it starts. */
function Suggested({ release: r, onStarted }: { release: Release; onStarted: (id: number) => void }) {
  const answer = useAnswer();
  const { key, field, problem } = useKey(answer);
  const send = (accept: boolean) =>
    answer.mutateAsync({ id: r.id, suggestion: r.suggestion!.id, accept, key }).then(
      (then) => then.id !== r.id && onStarted(then.id),
      () => {}, // it is said under the buttons
    );
  return (
    <NextStep release={r} suggestion={r.suggestion!} busy={answer.isPending} error={isAway(problem) ? "The guardian had fallen asleep. Try again once it is awake." : problem?.message} onAnswer={send}>
      {field}
    </NextStep>
  );
}

/** Why what was suggested has no buttons any more. Without a database the guardian forgets the whole release when it is restarted. */
function tooLate({ suggestion }: Release, last: Release | null, newer: boolean): string | null {
  if (suggestion?.answer !== "expired" && !(suggestion?.answer === null && !last)) return null;
  return `${newer ? "Another release was started since" : "The guardian was restarted"}, so what was suggested cannot be answered any more.`;
}

/** One release, going on or over, with what a person can do about it. `last` is the last one that the guardian knows. */
function OneRelease({ release: r, last, watch }: { release: Release; last: Release | null; watch: number }) {
  const mine = isMine(r);
  const newer = !!last && last.id !== r.id;
  const late = mine && tooLate(r, last, newer);
  const decide = useDecide();
  const deciding = !!r.question && !r.question.answered;
  const [, setAddress] = useUrlState("release");
  const linkTo = useLinkTo("release");
  const { after, suggestion } = r;
  useSpoken(r, watch, { mine });
  return (
    <ReleaseView
      release={r}
      watch={watch}
      mine={mine}
      now={!deciding ? "going" : mine ? "yours" : "theirs"}
      question={deciding ? (mine ? (
        <KeepQuestion release={r} busy={decide.isPending} error={decide.error?.message} onAnswer={(keep) => decide.mutate({ id: r.id, question: r.question!.id, keep })} />
      ) : (
        <p className="mb-6 text-sm text-muted"><WithoutAnswer release={r} /></p>
      )) : last && !newer && isOpen(r) ? (
        <Suggested release={r} onStarted={(id) => setAddress(String(id))} />
      ) : late && <p className="mb-6 max-w-[60ch] text-sm text-muted">{late}</p>}
      before={after ? { to: linkTo(after.id), version: after.version } : undefined}
      next={suggestion?.led_to ? { to: linkTo(suggestion.led_to), version: suggestion.version } : undefined}
    >
      <Ask release={r} />
    </ReleaseView>
  );
}

/** The release that is open. While it goes on it comes with the room, and later it is fetched once. */
function OpenRelease({ id, last, watch }: { id: number; last: Release | null; watch: number }) {
  const now = last?.id === id ? last : null;
  const past = usePast(id, !now);
  const release = now ?? past.data;
  if (release) return <OneRelease release={release} last={last} watch={watch} />;
  if (past.isError) return <Panel title="This release is not there"><ErrorState error={past.error} onRetry={() => past.refetch()} /></Panel>;
  return <DataState query={past} skeleton={<SkeletonRows rows={6} label="Loading a past release" />}>{() => null}</DataState>;
}

interface Props {
  room: Room;
  /** A release that was cut off because the guardian was restarted. */
  lost: Release | null;
  /** The version to begin with in the form. */
  first: string;
}

/** The guardian is awake: start a release, watch one, look at the old ones. */
export function LiveRoom({ room, lost, first }: Props) {
  const [address, setAddress] = useUrlState("release");
  const start = useStartRelease();
  const { key, field, problem } = useKey(start, room.limits.left === 0);
  const last = room.release;
  const going = isGoing(last);
  const open = address ? Number(address) : going ? last!.id : null;
  const elsewhere = going && last!.id !== open ? last : null; // somebody started one while another is being read

  // The one that is going on gets into the address, so that it is still open when it is over. One that is lost leaves it.
  useEffect(() => {
    if (lost && address === String(lost.id)) setAddress("");
    else if (!address && open !== null) setAddress(String(open));
  }, [address, open, lost, setAddress]);

  const started = elsewhere && `Release ${elsewhere.version} has started.`;
  useEffect(() => {
    if (started) announce(started);
  }, [started]);

  // Opening a release is like opening a page: it begins at its top, with the focus on it.
  const content = useRef<HTMLDivElement>(null);
  const opened = useRef(open);
  const { reset } = start;
  useEffect(() => {
    if (opened.current === open) return;
    opened.current = open;
    reset(); // somebody else was quicker, and now their release is open: no longer news when this one is over
    handOver(content.current!);
    scrollTo(0, 0);
  }, [open, reset]);

  // The buttons go away once this visitor has answered, or once it is too late for that, and the focus with them.
  const asked = !!last && isMine(last) && (last.question?.answered === false || isOpen(last));
  const before = useRef(asked);
  useEffect(() => {
    if (before.current && !asked && document.activeElement === document.body) handOver(content.current!);
    before.current = asked;
  }, [asked]);

  return (
    <div ref={content} className="space-y-6">
      {lost && (
        <p role="alert" className="max-w-[80ch] text-bad">
          The guardian was restarted in the middle of release {lost.version}, so that release was interrupted and has no result. Visitors are on {room.app.serving}.
        </p>
      )}
      <Panel
        title={`${room.app.name}, visitors get ${going ? last!.serving : room.app.serving}`}
        description={open === null ? room.app.about : undefined}
        action={elsewhere ? <Button variant="primary" onClick={() => setAddress(String(elsewhere.id))}>Watch it</Button> : !going && open !== null && <Button variant={open === last?.id && isOpen(last) ? "secondary" : "primary"} onClick={() => setAddress("")}>New release</Button>}
      >
        {elsewhere ? (
          <p>Release <span className="num">{elsewhere.version}</span> is going on right now.</p>
        ) : going ? (
          !isMine(last!) && <p className="text-ink-2">Somebody else started the release that is going on. Yours can start when it is over.</p>
        ) : open !== null ? null : room.releases.length > 0 ? (
          <StartRelease
            key={room.app.serving}
            offers={room.releases}
            first={first}
            limits={room.limits}
            busy={start.isPending}
            error={isAway(problem) ? "The guardian had fallen asleep. Press start again once it is awake." : problem?.message}
            onStart={(version) => start.mutate({ version, key })}
          >
            {field}
          </StartRelease>
        ) : (
          <p className="text-ink-2">There is no other version to release.</p>
        )}
      </Panel>
      {open !== null && <OpenRelease key={open} id={open} last={last} watch={room.watch_windows} />}
      <Panel title="Past releases">
        <PastReleases history={room.history} open={open ?? undefined} />
      </Panel>
    </div>
  );
}
