/**
 * Plays recorded releases as if a guardian were there, for building the release room without one (`npm run dev:mock`).
 *
 * They are only played faster. A question gets the recorded answer to the same question, and any other is refused, not
 * made up. The same goes for keeping a version: only what was decided then can be seen.
 */
import { ApiError } from "./api";
import { isRecorded, loadRecording, momentOf, type Recording } from "./recording";
import type { Offer, Release, Room } from "./release";

interface Played {
  id: number;
  recording: Recording;
  began: number;
  /** When the visitor answered "keep it, or not?". The recording waits for that. */
  decided?: number;
}

const FASTER = 15; // a minute and a half of release in six seconds
const ANSWER_MS = 500;
const TICKET = "recorded";
const RELEASES = 20;

const played: Played[] = []; // the newest first

function shown({ id, recording, began, decided }: Played): Release {
  const { frames } = recording;
  const answer = frames.findIndex((f) => f.question?.answered);
  const since = (from: number) => ((Date.now() - from) / 1000) * FASTER;
  let seconds = since(began);
  if (answer > 0) seconds = decided ? frames[answer].at_s + since(decided) : Math.min(seconds, frames[answer - 1].at_s);
  return momentOf(recording, seconds, id);
}

/** The room as it was in the recordings. Only what was recorded from the version that is serving can be released. */
async function room(): Promise<Room> {
  const release = played.length > 0 ? shown(played[0]) : null;
  const { room: before, after } = played.at(0)?.recording ?? (await loadRecording("1.0-1.1"));
  const around = release?.phase === "ended" ? after : before;
  const releases = around.releases.filter((o: Offer) => isRecorded(`${around.app.serving}-${o.version}`));
  const past = played.map(shown).filter((r) => r.phase === "ended");
  const limits = { releases: RELEASES, left: RELEASES - played.length, next_at: null };
  return { boot: "recorded", ...around, releases, release, limits, history: { lasting: true, trouble: null, releases: past } };
}

export async function play<T>(method: "GET" | "POST", path: string, body?: unknown, key?: string): Promise<T> {
  await new Promise((resolve) => setTimeout(resolve, 80));
  const last = played.at(0);
  if (path === "/room") return (await room()) as T;
  const found = played.find((p) => String(p.id) === path.split("/")[2]);
  if (path !== "/releases" && !found) throw new ApiError(404, "That release is not in the guardian's memory.");
  if (method === "GET") return shown(found!) as T;
  if (key === "wrong") throw new ApiError(401, "That is not the key of this guardian.");
  if (path === "/releases") {
    const { version } = body as { version: string };
    if (last && shown(last).phase !== "ended") throw new ApiError(409, `Release ${last.recording.release.version} is still going. Wait for it to end.`);
    const recording = await loadRecording(`${(await room()).app.serving}-${version}`);
    played.unshift({ id: played.length + 1, recording, began: Date.now() });
    return { ...shown(played[0]), ticket: TICKET } as T;
  }
  const { recording } = found!;
  if (path.endsWith("/decision")) {
    const { keep, ticket } = body as { keep: boolean; ticket: string };
    if (ticket !== TICKET) throw new ApiError(403, "Only the one who started this release can answer that.");
    const kept = recording.frames.at(-1)!.outcome === "kept";
    if (keep !== kept) throw new ApiError(501, `This is a recording, and in it ${recording.release.version} was ${kept ? "kept" : "not kept"}. Sample mode can only show that.`);
    found!.decided = Date.now();
    return shown(found!) as T;
  }
  const { text } = body as { text: string };
  const pair = recording.answers.find(([q]) => q.text === text);
  if (!pair) throw new ApiError(501, "Sample mode only has the answers that were recorded. Try one of the questions below.");
  await new Promise((resolve) => setTimeout(resolve, ANSWER_MS));
  return pair[1] as T;
}
