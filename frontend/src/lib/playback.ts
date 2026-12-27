/**
 * Plays recorded releases back, for building the release room without a guardian (`npm run dev:mock`).
 *
 * The recordings are what a real run of the online guardian showed, saved by scripts/record_release.py. They are only
 * played faster. A question gets the recorded answer to the same question, and any other is refused, not made up. The
 * same goes for keeping a version: only what was decided then can be seen.
 */
import { ApiError } from "./api";
import type { Entry, Fact, Offer, Release, Room } from "./release";

interface Frame extends Pick<Release, "phase" | "outcome" | "serving" | "question" | "thread"> {
  at_s: number;
  windows: number;
  facts: string[];
}
type Around = Pick<Room, "app" | "releases" | "watch_windows">;
interface Recording {
  /** What the page showed around the release, before it and after it. */
  room: Around;
  after: Around;
  release: Pick<Release, "version" | "title" | "from_version" | "started_at" | "windows" | "facts">;
  frames: Frame[];
  answers: [Entry, Entry][];
}
interface Played {
  id: number;
  recording: Recording;
  began: number;
  /** When the visitor answered "keep it, or not?". The recording waits for that. */
  decided?: number;
  asked: { at: number; pair: [Entry, Entry] }[];
}

const files = import.meta.glob<{ default: Recording }>("./recordings/*.json");
const recordings = new Map<string, Recording>(); // by the version it began with and the one it released, like 1.0-1.2
const FASTER = 15; // a minute and a half of release in six seconds
const ANSWER_MS = 500;

const played: Played[] = []; // the newest first

async function load() {
  for (const [path, file] of Object.entries(files)) recordings.set(path.split("/").at(-1)!.replace(".json", ""), (await file()).default);
}

function shown({ id, recording: { release, frames }, began, decided, asked }: Played): Release {
  const answer = frames.findIndex((f) => f.question?.answered);
  const since = (from: number) => ((Date.now() - from) / 1000) * FASTER;
  let seconds = since(began);
  if (answer > 0) seconds = decided ? frames[answer].at_s + since(decided) : Math.min(seconds, frames[answer - 1].at_s);
  const { at_s: _, windows, facts, thread, ...frame } = frames.filter((f) => f.at_s <= seconds).at(-1) ?? frames[0];
  const answers = asked.flatMap(({ at, pair: [question, reply] }): Entry[] => (Date.now() - at < ANSWER_MS ? [question, { ...reply, text: "Looking in the record.", facts: [], pending: true }] : [question, reply]));
  return { ...release, ...frame, id, facts: Object.fromEntries(facts.map((k): [string, Fact] => [k, release.facts[k]])), windows: release.windows.slice(0, windows), thread: [...thread, ...answers] };
}

/** The room as it was in the recordings. Only what was recorded from the version that is serving can be released. */
function room(): Room {
  const release = played.length > 0 ? shown(played[0]) : null;
  const { room: before, after } = played.at(0)?.recording ?? recordings.get("1.0-1.1")!;
  const around = release?.phase === "ended" ? after : before;
  const releases = around.releases.filter((o: Offer) => recordings.has(`${around.app.serving}-${o.version}`));
  const past = played.map(shown).filter((r) => r.phase === "ended");
  return { boot: "recorded", ...around, releases, release, history: { lasting: true, trouble: null, releases: past } };
}

export async function play<T>(method: "GET" | "POST", path: string, body?: unknown, key?: string): Promise<T> {
  if (recordings.size === 0) await load();
  await new Promise((resolve) => setTimeout(resolve, 80));
  const last = played.at(0);
  if (path === "/room") return room() as T;
  if (method === "GET") {
    const found = played.find((p) => path === `/releases/${p.id}`);
    if (!found) throw new ApiError(404, "That release is not in the guardian's memory.");
    return shown(found) as T;
  }
  if (!key || key === "wrong") throw new ApiError(401, "That is not the key of this guardian.");
  if (path === "/releases") {
    const { version } = body as { version: string };
    if (last && shown(last).phase !== "ended") throw new ApiError(409, `Release ${last.recording.release.version} is still going. Wait for it to end.`);
    const recording = recordings.get(`${room().app.serving}-${version}`);
    if (!recording) throw new ApiError(404, `There is no recording of ${version}.`);
    played.unshift({ id: played.length + 1, recording, began: Date.now(), asked: [] });
    return shown(played[0]) as T;
  }
  if (path.endsWith("/decision")) {
    const { frames, release } = last!.recording;
    const kept = frames.at(-1)!.outcome === "kept";
    if ((body as { keep: boolean }).keep !== kept) throw new ApiError(501, `This is a recording, and in it ${release.version} was ${kept ? "kept" : "not kept"}. Sample mode can only show that.`);
    last!.decided = Date.now();
    return shown(last!) as T;
  }
  const { text } = body as { text: string };
  const pair = last!.recording.answers.find(([q]) => q.text === text);
  if (!pair) throw new ApiError(501, "Sample mode only has the answers that were recorded. Try one of the questions below.");
  last!.asked.push({ at: Date.now(), pair: pair.map((e) => ({ ...e, seq: e.seq + 100 * (last!.asked.length + 1) })) as [Entry, Entry] });
  return { asked: true } as T;
}
