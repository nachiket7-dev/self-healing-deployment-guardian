/**
 * Plays recorded releases back, for building the release room without a guardian (`npm run dev:mock`).
 *
 * The recordings are what a real run of the online guardian showed, saved by scripts/record_release.py. They are only
 * played faster. A question gets the recorded answer to the same question, and any other is refused, not made up.
 */
import { ApiError } from "./api";
import type { Entry, Fact, Release, Room } from "./release";

interface Frame extends Pick<Release, "phase" | "outcome" | "serving" | "thread"> {
  at_s: number;
  windows: number;
  facts: string[];
}
interface Recording {
  room: Pick<Room, "app" | "releases" | "watch_windows">;
  release: Pick<Release, "version" | "title" | "from_version" | "started_at" | "windows" | "facts">;
  frames: Frame[];
  answers: [Entry, Entry][];
}

const files = import.meta.glob<{ default: Recording }>("./recordings/*.json");
const recordings = new Map<string, Recording>();
const FASTER = 15; // a minute and a half of release in six seconds
const ANSWER_MS = 500;

let last: { id: number; version: string; began: number; asked: { at: number; pair: [Entry, Entry] }[] } | null = null;

async function load() {
  for (const [path, file] of Object.entries(files)) {
    const recording = (await file()).default;
    recordings.set(path.split("/").at(-1)!.replace(".json", ""), recording);
  }
}

function now(): Release | null {
  if (!last) return null;
  const { release, frames } = recordings.get(last.version)!;
  const seconds = ((Date.now() - last.began) / 1000) * FASTER;
  const frame = frames.filter((f) => f.at_s <= seconds).at(-1) ?? frames[0];
  const facts = Object.fromEntries(frame.facts.map((k): [string, Fact] => [k, release.facts[k]]));
  const asked = last.asked.flatMap(({ at, pair: [question, answer] }): Entry[] => (Date.now() - at < ANSWER_MS ? [question, { ...answer, text: "Looking in the record.", facts: [], pending: true }] : [question, answer]));
  const { at_s: _, ...shown } = frame;
  return { ...release, ...shown, id: last.id, facts, windows: release.windows.slice(0, frame.windows), thread: [...frame.thread, ...asked] };
}

export async function play<T>(method: "GET" | "POST", path: string, body?: unknown, key?: string): Promise<T> {
  if (recordings.size === 0) await load();
  await new Promise((resolve) => setTimeout(resolve, 80));
  const release = now();
  if (method === "GET") return { boot: "recorded", ...[...recordings.values()][0].room, release } as T;
  if (!key || key === "wrong") throw new ApiError(401, "That is not the key of this guardian.");
  if (path === "/releases") {
    const { version } = body as { version: string };
    if (release && release.phase !== "ended") throw new ApiError(409, `Release ${release.version} is still going. Wait for it to end.`);
    if (!recordings.has(version)) throw new ApiError(404, `There is no recording of ${version}.`);
    last = { id: (last?.id ?? 0) + 1, version, began: Date.now(), asked: [] };
    return now() as T;
  }
  const { text } = body as { text: string };
  const pair = recordings.get(last!.version)!.answers.find(([q]) => q.text === text);
  if (!pair) throw new ApiError(501, "Sample mode only has the answers that were recorded. Try one of the questions below.");
  last!.asked.push({ at: Date.now(), pair: pair.map((e) => ({ ...e, seq: e.seq + 100 * (last!.asked.length + 1) })) as [Entry, Entry] });
  return { asked: true } as T;
}
